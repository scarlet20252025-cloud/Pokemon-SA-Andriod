/*
** zipassetio.h
**
** This file is part of mkxp.
**
** SA drop-in overlay, docs/12 (免复制挂载): mount the game archive that is
** stored (uncompressed) inside the APK as assets/game.zip without copying it
** to the writable data directory.
**
** The Java shell (DeployActivity) opens the asset with AssetManager.openFd(),
** detaches the ParcelFileDescriptor and publishes fd + startOffset + length
** through static fields. Native reads those fields in main.cpp and stores the
** window here; FileSystem::addZipAsset() wraps it in a PHYSFS_Io, so PhysFS'
** own zip archiver parses the archive straight out of the APK.
**
** Header-only on purpose: app/jni/mkxp-z.mk lists its sources explicitly and
** is not part of this overlay. Every function is inline, the single Source
** instance is a function-local static shared by all translation units.
**
** Read path: pread(fd, buf, len, offset + pos). pread never touches the file
** offset, so the per-entry duplicates returned by duplicate() are safe to use
** from several Ruby/PhysFS threads at once. The fd itself is owned by the
** Java side and is intentionally never closed there; every PHYSFS_Io owns its
** own dup() and closes only that duplicate in destroy().
*/

#ifndef MKXP_ZIPASSETIO_H
#define MKXP_ZIPASSETIO_H

#include <stdint.h>
#include <string.h>

#include <string>

#include <physfs.h>

#ifdef __ANDROID__

#include <errno.h>
#include <fcntl.h>
#include <new>
#include <sys/stat.h>
#include <unistd.h>

namespace zipasset
{

struct Source
{
	int fd;          /* Java-owned fd of the APK; not closed here */
	int64_t offset;  /* start of assets/game.zip inside the APK */
	int64_t length;  /* declared uncompressed asset length */
};

inline Source &source()
{
	static Source s = { -1, 0, 0 };
	return s;
}

inline bool active()
{
	return source().fd >= 0 && source().length > 0;
}

inline int64_t length()
{
	return source().length;
}

/* Set by FileSystem::addZipAsset() on success; main.cpp uses it to disarm the
 * shell's attempt marker only after the whole engine init succeeded. */
inline bool &mountedFlag()
{
	static bool value = false;
	return value;
}

inline void markMounted()
{
	mountedFlag() = true;
}

inline bool mounted()
{
	return mountedFlag();
}

/* Search-path entry name the archive was mounted under ("game.zip"). The
 * disk path-cache stamp uses it to recognise the virtual mount even when a
 * stale copy of the same archive name still exists in the cwd. */
inline std::string &mountNameRef()
{
	static std::string name;
	return name;
}

inline void setMountName(const char *name)
{
	mountNameRef() = name ? name : "";
}

inline bool isMountPath(const char *path)
{
	return path && !mountNameRef().empty() && mountNameRef() == path;
}

inline void clear()
{
	Source &s = source();
	s.fd = -1;
	s.offset = 0;
	s.length = 0;
}

/* Guard against a stale fd number (e.g. the activity was recreated after a
 * process death and the static field still holds an old value): the window
 * must exist in the file and start with a zip signature. */
inline bool probe(int fd, int64_t offset, int64_t length)
{
	if (fd < 0 || offset < 0 || length <= 0)
		return false;

	struct stat st;
	if (fstat(fd, &st) != 0)
		return false;
	/* Subtraction instead of offset+length: a bogus (very large) pair from
	 * the Java side must not overflow int64 and slip past the bound. */
	if (offset > (int64_t) st.st_size ||
	    length > (int64_t) st.st_size - offset)
		return false;

	unsigned char sig[4];
	ssize_t got;
	do {
		got = pread(fd, sig, sizeof(sig), (off_t) offset);
	} while (got < 0 && errno == EINTR);
	if (got != (ssize_t) sizeof(sig))
		return false;

	return sig[0] == 'P' && sig[1] == 'K' &&
	       ((sig[2] == 3 && sig[3] == 4) || (sig[2] == 5 && sig[3] == 6));
}

inline bool set(int fd, int64_t offset, int64_t length)
{
	if (!probe(fd, offset, length))
		return false;
	Source &s = source();
	s.fd = fd;
	s.offset = offset;
	s.length = length;
	return true;
}

inline uint64_t fnv1a(uint64_t h, const void *data, size_t len)
{
	const unsigned char *p = (const unsigned char *) data;
	for (size_t i = 0; i < len; ++i) {
		h ^= p[i];
		h *= 0x100000001b3ULL;
	}
	return h;
}

/* Identity of the backing APK. The disk path cache stamp needs to change on
 * an APK update even though the mount name ("game.zip") is not a real file. */
inline bool fingerprint(uint64_t &out)
{
	if (!active())
		return false;

	struct stat st;
	if (fstat(source().fd, &st) != 0)
		return false;

	uint64_t h = 0xcbf29ce484222325ULL;
	uint64_t size = (uint64_t) st.st_size;
	h = fnv1a(h, &size, sizeof(size));
	h = fnv1a(h, &st.st_mtime, sizeof(st.st_mtime));
	out = h;
	return true;
}

struct FdIo
{
	PHYSFS_Io io;   /* must stay first; io.opaque points back to this */
	int fd;
	int64_t offset;
	int64_t length;
	int64_t pos;
};

inline PHYSFS_sint64 ioRead(PHYSFS_Io *io, void *buf, PHYSFS_uint64 len)
{
	FdIo *self = (FdIo *) io->opaque;
	int64_t avail = self->length - self->pos;
	if (avail <= 0) {
		PHYSFS_setErrorCode(PHYSFS_ERR_OK);
		return 0;
	}
	/* Compare in unsigned space: casting a length above INT64_MAX to
	 * int64 would go negative and bypass the clamp below. */
	if (len >= (PHYSFS_uint64) avail)
		len = (PHYSFS_uint64) avail;

	ssize_t got;
	do {
		got = pread(self->fd, buf, (size_t) len,
		            (off_t) (self->offset + self->pos));
	} while (got < 0 && errno == EINTR);

	if (got < 0) {
		PHYSFS_setErrorCode(PHYSFS_ERR_OS_ERROR);
		return -1;
	}

	self->pos += got;
	PHYSFS_setErrorCode(PHYSFS_ERR_OK);
	return (PHYSFS_sint64) got;
}

inline PHYSFS_sint64 ioWrite(PHYSFS_Io *, const void *, PHYSFS_uint64)
{
	PHYSFS_setErrorCode(PHYSFS_ERR_READ_ONLY);
	return -1;
}

inline int ioSeek(PHYSFS_Io *io, PHYSFS_uint64 offset)
{
	FdIo *self = (FdIo *) io->opaque;
	if (offset > (PHYSFS_uint64) self->length) {
		PHYSFS_setErrorCode(PHYSFS_ERR_PAST_EOF);
		return 0;
	}
	self->pos = (int64_t) offset;
	PHYSFS_setErrorCode(PHYSFS_ERR_OK);
	return 1;
}

inline PHYSFS_sint64 ioTell(PHYSFS_Io *io)
{
	return ((FdIo *) io->opaque)->pos;
}

inline PHYSFS_sint64 ioLength(PHYSFS_Io *io)
{
	return ((FdIo *) io->opaque)->length;
}

inline int ioFlush(PHYSFS_Io *)
{
	PHYSFS_setErrorCode(PHYSFS_ERR_OK);
	return 1;
}

inline void ioDestroy(PHYSFS_Io *io)
{
	FdIo *self = (FdIo *) io->opaque;
	close(self->fd);
	delete self;
}

inline PHYSFS_Io *ioDuplicate(PHYSFS_Io *io)
{
	FdIo *self = (FdIo *) io->opaque;
	int fd;
	do {
		fd = dup(self->fd);
	} while (fd < 0 && errno == EINTR);
	if (fd < 0) {
		PHYSFS_setErrorCode(PHYSFS_ERR_OS_ERROR);
		return NULL;
	}

	FdIo *copy = new (std::nothrow) FdIo(*self);
	if (!copy) {
		close(fd);
		PHYSFS_setErrorCode(PHYSFS_ERR_OUT_OF_MEMORY);
		return NULL;
	}

	copy->fd = fd;
	copy->io.opaque = copy;
	PHYSFS_setErrorCode(PHYSFS_ERR_OK);
	return &copy->io;
}

/* Build an Io over the current source. The caller owns it until
 * PHYSFS_mountIo(): on success PhysFS destroys it at unmount, on failure the
 * caller must call io->destroy(io) itself (documented PhysFS 3.2 behaviour). */
inline PHYSFS_Io *createIo()
{
	if (!active())
		return NULL;

	int fd;
	do {
		fd = dup(source().fd);
	} while (fd < 0 && errno == EINTR);
	if (fd < 0)
		return NULL;

	FdIo *self = new (std::nothrow) FdIo;
	if (!self) {
		close(fd);
		return NULL;
	}

	memset(self, 0, sizeof(*self));
	self->io.version = 0;
	self->io.opaque = self;
	self->io.read = ioRead;
	self->io.write = ioWrite;
	self->io.seek = ioSeek;
	self->io.tell = ioTell;
	self->io.length = ioLength;
	self->io.duplicate = ioDuplicate;
	self->io.flush = ioFlush;
	self->io.destroy = ioDestroy;
	self->fd = fd;
	self->offset = source().offset;
	self->length = source().length;
	self->pos = 0;

	return &self->io;
}

} // namespace zipasset

#else /* !__ANDROID__ */

namespace zipasset
{
struct Source
{
	int fd;
	int64_t offset;
	int64_t length;
};

inline Source &source()
{
	static Source s = { -1, 0, 0 };
	return s;
}

inline bool active() { return false; }
inline int64_t length() { return 0; }
inline void markMounted() { }
inline bool mounted() { return false; }
inline void setMountName(const char *) { }
inline bool isMountPath(const char *) { return false; }
inline bool fingerprint(uint64_t &) { return false; }
inline PHYSFS_Io *createIo() { return NULL; }
}

#endif /* __ANDROID__ */

#endif /* MKXP_ZIPASSETIO_H */