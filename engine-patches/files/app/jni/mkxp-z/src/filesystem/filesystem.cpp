/*
** filesystem.cpp
**
** This file is part of mkxp.
**
** Copyright (C) 2013 Jonas Kulla <Nyocurio@gmail.com>
**
** mkxp is free software: you can redistribute it and/or modify
** it under the terms of the GNU General Public License as published by
** the Free Software Foundation, either version 2 of the License, or
** (at your option) any later version.
**
** mkxp is distributed in the hope that it will be useful,
** but WITHOUT ANY WARRANTY; without even the implied warranty of
** MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
** GNU General Public License for more details.
**
** You should have received a copy of the GNU General Public License
** along with mkxp.  If not, see <http://www.gnu.org/licenses/>.
*/

#include "filesystem.h"

#ifdef __ANDROID__
#include <android/log.h>
#endif
#include "util/boost-hash.h"
#include "util/debugwriter.h"
#include "util/exception.h"
#include "util/util.h"
#include "display/font.h"
#include "crypto/rgssad.h"

#include "eventthread.h"
#include "sharedstate.h"

#include <physfs.h>
#include "zipassetio.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <dirent.h>
#include <map>
#include <mutex>
#include <set>
#include <stack>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

/* GBK->UTF-8 aliasing for zip mounts (see below). libiconv is already a
 * static dependency of this module (util/encoding.h uses it on every host). */
#if defined(__APPLE__) || defined(__ANDROID__) || defined(__linux__)
#include <iconv.h>
#endif

#ifdef __WIN32__
#include <direct.h>
#endif

#ifdef __ANDROID__
#include <SDL.h>
#include <jni.h>

// https://stackoverflow.com/a/46871051/13295652
static jobject getJNIGlobalContext(JNIEnv *env)
{
	jclass clsActivityThread = env->FindClass("android/app/ActivityThread");
	jmethodID midCurrentActivityThread = env->GetStaticMethodID(clsActivityThread, "currentActivityThread", "()Landroid/app/ActivityThread;");
	jobject activityThread = env->CallStaticObjectMethod(clsActivityThread, midCurrentActivityThread);

	jmethodID getApplication = env->GetMethodID(clsActivityThread, "getApplication", "()Landroid/app/Application;");
	jobject context = env->CallObjectMethod(activityThread, getApplication);

	env->DeleteLocalRef(clsActivityThread);
	env->DeleteLocalRef(activityThread);

	return context;
}
#endif

struct SDLRWIoContext
{
	SDL_RWops *ops;
	std::string filename;

	SDLRWIoContext(const char *filename)
		: ops(SDL_RWFromFile(filename, "r")), filename(filename)
	{
		if (!ops)
			throw Exception(Exception::SDLError, "Failed to open file: %s", SDL_GetError());
	}

	~SDLRWIoContext()
	{
		SDL_RWclose(ops);
	}
};

static PHYSFS_Io *createSDLRWIo(const char *filename);

static SDL_RWops *getSDLRWops(PHYSFS_Io *io) {
  return static_cast<SDLRWIoContext *>(io->opaque)->ops;
}

static PHYSFS_sint64 SDLRWIoRead(struct PHYSFS_Io *io, void *buf,
                                 PHYSFS_uint64 len) {
  return SDL_RWread(getSDLRWops(io), buf, 1, len);
}

static int SDLRWIoSeek(struct PHYSFS_Io *io, PHYSFS_uint64 offset) {
  return (SDL_RWseek(getSDLRWops(io), offset, RW_SEEK_SET) != -1);
}

static PHYSFS_sint64 SDLRWIoTell(struct PHYSFS_Io *io) {
  return SDL_RWseek(getSDLRWops(io), 0, RW_SEEK_CUR);
}

static PHYSFS_sint64 SDLRWIoLength(struct PHYSFS_Io *io) {
  return SDL_RWsize(getSDLRWops(io));
}

static struct PHYSFS_Io *SDLRWIoDuplicate(struct PHYSFS_Io *io) {
  SDLRWIoContext *ctx = static_cast<SDLRWIoContext *>(io->opaque);
  int64_t offset = io->tell(io);
  PHYSFS_Io *dup = createSDLRWIo(ctx->filename.c_str());

  if (dup)
    SDLRWIoSeek(dup, offset);

  return dup;
}

static void SDLRWIoDestroy(struct PHYSFS_Io *io) {
  delete static_cast<SDLRWIoContext *>(io->opaque);
  delete io;
}

static PHYSFS_Io SDLRWIoTemplate = {0,
                                    0, /* version, opaque */
                                    SDLRWIoRead,
                                    0, /* write */
                                    SDLRWIoSeek,
                                    SDLRWIoTell,
                                    SDLRWIoLength,
                                    SDLRWIoDuplicate,
                                    0, /* flush */
                                    SDLRWIoDestroy};

static PHYSFS_Io *createSDLRWIo(const char *filename) {
  SDLRWIoContext *ctx;

  try {
    ctx = new SDLRWIoContext(filename);
  } catch (const Exception &e) {
    Debug() << "Failed mounting" << filename;
    return 0;
  }

  PHYSFS_Io *io = new PHYSFS_Io;
  *io = SDLRWIoTemplate;
  io->opaque = ctx;

  return io;
}

static inline PHYSFS_File *sdlPHYS(SDL_RWops *ops) {
  return static_cast<PHYSFS_File *>(ops->hidden.unknown.data1);
}

static Sint64 SDL_RWopsSize(SDL_RWops *ops) {
  PHYSFS_File *f = sdlPHYS(ops);

  if (!f)
    return -1;

  return PHYSFS_fileLength(f);
}

static Sint64 SDL_RWopsSeek(SDL_RWops *ops, int64_t offset, int whence) {
  PHYSFS_File *f = sdlPHYS(ops);

  if (!f)
    return -1;

  int64_t base;

  switch (whence) {
  default:
  case RW_SEEK_SET:
    base = 0;
    break;
  case RW_SEEK_CUR:
    base = PHYSFS_tell(f);
    break;
  case RW_SEEK_END:
    base = PHYSFS_fileLength(f);
    break;
  }

  int result = PHYSFS_seek(f, base + offset);

  return (result != 0) ? PHYSFS_tell(f) : -1;
}

static size_t SDL_RWopsRead(SDL_RWops *ops, void *buffer, size_t size,
                            size_t maxnum) {
  PHYSFS_File *f = sdlPHYS(ops);

  if (!f)
    return 0;

  PHYSFS_sint64 result = PHYSFS_readBytes(f, buffer, size * maxnum);

  return (result != -1) ? (result / size) : 0;
}

static size_t SDL_RWopsWrite(SDL_RWops *ops, const void *buffer, size_t size,
                             size_t num) {
  PHYSFS_File *f = sdlPHYS(ops);

  if (!f)
    return 0;

  PHYSFS_sint64 result = PHYSFS_writeBytes(f, buffer, size * num);

  return (result != -1) ? (result / size) : 0;
}

static int SDL_RWopsClose(SDL_RWops *ops) {
  PHYSFS_File *f = sdlPHYS(ops);

  if (!f)
    return -1;

  int result = PHYSFS_close(f);
  ops->hidden.unknown.data1 = 0;

  return (result != 0) ? 0 : -1;
}

static int SDL_RWopsCloseFree(SDL_RWops *ops) {
  int result = SDL_RWopsClose(ops);

  SDL_FreeRW(ops);

  return result;
}

/* Copies the first srcN characters from src into dst,
 * or the full string if srcN == -1. Never writes more
 * than dstMax, and guarantees dst to be null terminated.
 * Returns copied bytes (minus terminating null) */
static size_t strcpySafe(char *dst, const char *src, size_t dstMax, int srcN) {
  if (srcN < 0)
    srcN = strlen(src);

  size_t cpyMax = std::min<size_t>(dstMax - 1, srcN);

  memcpy(dst, src, cpyMax);
  dst[cpyMax] = '\0';

  return cpyMax;
}

/* Attempt to locate an extension string in a filename.
 * Either a pointer into the input string pointing at the
 * extension, or null is returned */
static const char *findExt(const char *filename) {
  size_t len;

  for (len = strlen(filename); len > 0; --len) {
    if (filename[len] == '/')
      return 0;

    if (filename[len] == '.')
      return &filename[len + 1];
  }

  return 0;
}

static void initReadOps(PHYSFS_File *handle, SDL_RWops &ops, bool freeOnClose) {
  ops.size = SDL_RWopsSize;
  ops.seek = SDL_RWopsSeek;
  ops.read = SDL_RWopsRead;
  ops.write = SDL_RWopsWrite;

  if (freeOnClose)
    ops.close = SDL_RWopsCloseFree;
  else
    ops.close = SDL_RWopsClose;

  ops.type = SDL_RWOPS_PHYSFS;
  ops.hidden.unknown.data1 = handle;
}

static void strTolower(std::string &str) {
  for (size_t i = 0; i < str.size(); ++i)
    str[i] = tolower(static_cast<unsigned char>(str[i]));
}

const Uint32 SDL_RWOPS_PHYSFS = SDL_RWOPS_UNKNOWN + 10;

/* ---- Zip-mount GBK name aliasing (SA drop-in overlay) ----
 *
 * The author's game.zip stores non-ASCII entry names as GBK bytes without
 * the ZIP UTF-8 flag (docs/04). PHYSFS treats archive names as opaque bytes,
 * while the game scripts and data are UTF-8 (verified on Data/Scripts.rxdata:
 * the literal "宝可梦" appears 307 times as UTF-8 and 0 times as GBK). A
 * request such as "Graphics/Faces/坂木.png" therefore never matches the raw
 * GBK entry of the same logical name.
 *
 * The fallbacks below only run after the normal PhysFS lookup failed, and
 * only for names containing non-ASCII bytes: enumerate the parent directory,
 * compare the request against each entry name both as raw bytes and as a
 * GBK->UTF-8 decode, and hand the raw entry name back for opening. ASCII
 * names (99.9% of the tree) keep the fast path and never enumerate.
 */
static bool fsHasNonAscii(const std::string &s)
{
	for (size_t i = 0; i < s.size(); ++i)
		if (static_cast<unsigned char>(s[i]) >= 0x80)
			return true;
	return false;
}

/* Strict-enough UTF-8 check, used to tell a UTF-8 archive name (valid
 * sequence) from a raw GBK one (usually invalid). Overlongs / surrogates are
 * not rejected: the only decision here is "decode as GBK or keep as is". */
static bool fsIsValidUtf8(const std::string &s)
{
	const unsigned char *p = reinterpret_cast<const unsigned char *>(s.data());
	const size_t n = s.size();

	size_t i = 0;
	while (i < n) {
		const unsigned char c = p[i];
		size_t len;

		if (c < 0x80) {
			++i;
			continue;
		} else if ((c & 0xe0) == 0xc0) {
			len = 2;
		} else if ((c & 0xf0) == 0xe0) {
			len = 3;
		} else if ((c & 0xf8) == 0xf0) {
			len = 4;
		} else {
			return false;
		}

		if (i + len > n)
			return false;
		for (size_t k = 1; k < len; ++k)
			if ((p[i + k] & 0xc0) != 0x80)
				return false;
		i += len;
	}

	return true;
}

/* Decode one name from GBK (CP936). Returns false when libiconv is missing
 * or the bytes are not valid GBK; callers then simply keep the raw name.
 * Results are memoized: a single Chinese asset lookup can walk hundreds of
 * archive entries, and iconv_open() per entry is not free. */
static bool fsGbkToUtf8Uncached(const char *in, std::string &out)
{
#if defined(__APPLE__) || defined(__ANDROID__) || defined(__linux__)
	iconv_t cd = iconv_open("UTF-8", "GBK");
	if (cd == (iconv_t)-1)
		cd = iconv_open("UTF-8", "CP936");
	if (cd == (iconv_t)-1)
		return false;

	size_t inLen = strlen(in);
	size_t outCap = inLen * 4 + 16;
	out.assign(outCap, '\0');

	char *inPtr = const_cast<char *>(in);
	char *outPtr = &out[0];
	size_t inLeft = inLen;
	size_t outLeft = outCap;

	size_t rc = iconv(cd, &inPtr, &inLeft, &outPtr, &outLeft);
	iconv_close(cd);

	if (rc == (size_t)-1 || inLeft != 0)
		return false;

	out.resize(outCap - outLeft);
	return true;
#else
	(void)in;
	(void)out;
	return false;
#endif
}

static bool fsGbkToUtf8(const char *in, std::string &out)
{
	static std::mutex cacheLock;
	static std::map<std::string, std::string> cache;

	std::string key(in);
	{
		std::lock_guard<std::mutex> lock(cacheLock);
		std::map<std::string, std::string>::const_iterator it = cache.find(key);
		if (it != cache.end()) {
			out = it->second;
			return !out.empty();
		}
	}

	std::string decoded;
	bool ok = fsGbkToUtf8Uncached(in, decoded);

	{
		std::lock_guard<std::mutex> lock(cacheLock);
		cache[key] = ok ? decoded : std::string();
	}

	out = decoded;
	return ok;
}

/* Compare the entry directory against a (possibly UTF-8) request and return
 * the UTF-8 spelling that matched. `want` is the caller's basename (already
 * lower case when the path cache is active); `wantN` is the byte prefix to
 * compare, matching upstream's extension-supplementing logic. */
static bool fsMatchEntryName(const char *raw, const char *want, size_t wantN,
                             bool foldCase, bool allowAlias,
                             std::string &matched, bool &usedAlias)
{
	std::string cand(raw);
	if (foldCase)
		strTolower(cand);

	if (cand.size() >= wantN && !strncmp(cand.c_str(), want, wantN)) {
		char last = (wantN < cand.size()) ? cand[wantN] : '\0';
		if (last == '.' || last == '\0') {
			matched = cand;
			usedAlias = false;
			return true;
		}
	}

	bool wantNonAscii = false;
	for (size_t i = 0; i < wantN; ++i)
		if (static_cast<unsigned char>(want[i]) >= 0x80) {
			wantNonAscii = true;
			break;
		}

	if (!allowAlias || !wantNonAscii || !fsHasNonAscii(raw))
		return false;

	std::string decoded;
	if (!fsGbkToUtf8(raw, decoded))
		return false;
	if (foldCase)
		strTolower(decoded);

	if (decoded.size() < wantN || strncmp(decoded.c_str(), want, wantN))
		return false;

	char last = (wantN < decoded.size()) ? decoded[wantN] : '\0';
	if (last != '.' && last != '\0')
		return false;

	matched = decoded;
	usedAlias = true;
	return true;
}

struct AliasEnumData
{
	const std::string *wantLower;
	std::string rawName;
};

static PHYSFS_EnumerateCallbackResult aliasEnumCB(void *d, const char *,
                                                  const char *fname)
{
	AliasEnumData &data = *static_cast<AliasEnumData *>(d);

	std::string cand(fname);
	strTolower(cand);
	if (cand == *data.wantLower) {
		data.rawName = fname;
		return PHYSFS_ENUM_STOP;
	}

	std::string decoded;
	if (fsGbkToUtf8(fname, decoded)) {
		strTolower(decoded);
		if (decoded == *data.wantLower) {
			data.rawName = fname;
			return PHYSFS_ENUM_STOP;
		}
	}

	return PHYSFS_ENUM_OK;
}

/* Resolve one path component to the archive's raw spelling: literal first,
 * then a case/GBK-insensitive scan of the already-resolved parent. */
static bool fsResolveComponent(const std::string &parent,
                               const std::string &wantComp,
                               std::string &rawOut)
{
	std::string literal = parent.empty() ? wantComp : parent + "/" + wantComp;

	PHYSFS_Stat st;
	if (PHYSFS_stat(literal.c_str(), &st)) {
		rawOut = wantComp;
		return true;
	}

	std::string wantLower(wantComp);
	strTolower(wantLower);

	AliasEnumData data;
	data.wantLower = &wantLower;

	if (!PHYSFS_enumerate(parent.c_str(), aliasEnumCB, &data))
		return false;
	if (data.rawName.empty())
		return false;

	rawOut = data.rawName;
	return true;
}

/* Rebuild a directory path from the raw archive spellings, component by
 * component. Needed because a GBK zip may also store non-ASCII *directory*
 * names, and because the request may use a different case than the archive
 * in any component; PhysFS itself is byte- and case-sensitive. Only runs on
 * the alias fallback path, i.e. after the plain lookup already failed. */
static bool fsResolveDirAlias(const std::string &dir, std::string &out)
{
	/* PERF/COMPAT: alias rewrite disabled (it broke normal ASCII path
	 * resolution: title menu/input failed). Exact path only. */
	out = dir;
	return true;
	out.clear();
	if (dir.empty())
		return true;

	std::string cur;
	size_t start = 0;
	while (start <= dir.size()) {
		size_t slash = dir.find('/', start);
		std::string comp = (slash == std::string::npos) ?
		                   dir.substr(start) : dir.substr(start, slash - start);
		if (!comp.empty()) {
			std::string raw;
			if (!fsResolveComponent(cur, comp, raw))
				return false;
			cur = cur.empty() ? raw : cur + "/" + raw;
		}
		if (slash == std::string::npos)
			break;
		start = slash + 1;
	}

	out = cur;
	return true;
}

/* Resolve a UTF-8 request to the raw (GBK) archive path. Only used after a
 * normal PhysFS open/exists failed and only for non-ASCII basenames. */
/* GBK->UTF-8 alias cache: lower(utf8 path) -> raw archive path. Without it,
 * every open of a Chinese-named resource enumerates its whole directory
 * (fsResolveUtf8Alias), which is what makes menus stall on any CPU. */
static std::map<std::string, std::string> gGbkAliasCache;
static std::mutex gGbkAliasCacheLock;

static bool fsResolveUtf8Alias(const std::string &normPath, std::string &rawOut)
{
	{
		std::string cacheKey(normPath);
		strTolower(cacheKey);
		std::lock_guard<std::mutex> lock(gGbkAliasCacheLock);
		std::map<std::string, std::string>::const_iterator ci = gGbkAliasCache.find(cacheKey);
		if (ci != gGbkAliasCache.end()) {
			rawOut = ci->second;
			return true;
		}
	}

	size_t slash = normPath.find_last_of('/');
	std::string dir = (slash == std::string::npos) ?
	                  std::string() : normPath.substr(0, slash);
	std::string base = (slash == std::string::npos) ?
	                   normPath : normPath.substr(slash + 1);

	if (base.empty() || !fsHasNonAscii(base))
		return false;

	std::string wantLower(base);
	strTolower(wantLower);

	std::string realDir;
	if (!fsResolveDirAlias(dir, realDir))
		return false;

	AliasEnumData data;
	data.wantLower = &wantLower;

	if (!PHYSFS_enumerate(realDir.c_str(), aliasEnumCB, &data))
		return false;
	if (data.rawName.empty())
		return false;

	rawOut = realDir.empty() ? data.rawName : realDir + "/" + data.rawName;
	{
		std::string cacheKey(normPath);
		strTolower(cacheKey);
		std::lock_guard<std::mutex> lock(gGbkAliasCacheLock);
		gGbkAliasCache[cacheKey] = rawOut;
	}
	return true;
}

/* ---- Directory listing for the System.listdir binding (docs/14 §4.1) ----
 * PhysFS enumerates direct children. Archive names are raw bytes: UTF-8 ones
 * (valid sequence) are returned untouched, GBK ones are decoded so Ruby gets
 * a usable UTF-8 string. */
struct ListDirEnumData
{
	std::vector<std::string> *out;
	std::set<std::string> *seen;
	bool utf8;
};

static PHYSFS_EnumerateCallbackResult listDirEnumCB(void *d, const char *,
                                                    const char *fname)
{
	ListDirEnumData &data = *static_cast<ListDirEnumData *>(d);
	std::string name(fname);

	if (data.utf8 && fsHasNonAscii(name) && !fsIsValidUtf8(name)) {
		std::string decoded;
		if (fsGbkToUtf8(name.c_str(), decoded))
			name = decoded;
	}

	/* PhysFS enumerates every mount without deduplicating, and the shell
	 * extracts a few bootstrap files into the cwd that also exist in the
	 * archive: keep the first (highest-priority mount) spelling only. */
	if (data.seen->insert(name).second)
		data.out->push_back(name);

	return PHYSFS_ENUM_OK;
}

/* Diagnostic timers (E-level only; vivo drops i/d). These answer "where do
 * menu stalls spend time": openRead vs listDir. Counters are cumulative. */
static std::atomic<uint64_t> gPksaOpenNs(0);
static std::atomic<uint64_t> gPksaOpenN(0);
static std::atomic<uint64_t> gPksaListNs(0);
static std::atomic<uint64_t> gPksaListN(0);

struct FileSystemPrivate {
  /* Maps: lower case full filepath,
   * To:   mixed case full filepath */
  BoostHash<std::string, std::string> pathCache;
  /* Maps: lower case directory path,
   * To:   list of lower case filenames */
  BoostHash<std::string, std::vector<std::string>> fileLists;

  /* This is for compatibility with games that take Windows'
   * case insensitivity for granted */
  bool havePathCache;

  /* Disk persistence state for the path cache (SA drop-in overlay) */
  bool diskCacheEnabled;
  bool symlinksAllowed;
  std::string diskCachePath;

  /* Zip-mount GBK name aliasing (SA drop-in overlay). Off unless the game
   * folder was mounted as an archive, so extracted-directory behavior is
   * byte-for-byte the upstream one. */
  bool utf8Aliases;
};

static void throwPhysfsError(const char *desc) {
  PHYSFS_ErrorCode ec = PHYSFS_getLastErrorCode();
  const char *englishStr = PHYSFS_getErrorByCode(ec);

  throw Exception(Exception::PHYSFSError, "%s: %s", desc, englishStr);
}

FileSystem::FileSystem(const char *argv0, bool allowSymlinks)
{
#ifdef __ANDROID__
	// Get JNI environment and context
	JNIEnv *jenv = (JNIEnv *)SDL_AndroidGetJNIEnv();
	jobject jctx = getJNIGlobalContext(jenv);

	// PHYSFS_AndroidInit struct
	PHYSFS_AndroidInit ainit;
	ainit.jnienv = jenv;
	ainit.context = jctx;

	if (PHYSFS_init((char *)&ainit) == 0)
		throwPhysfsError("Error initializing PhysFS");
#else
	if (PHYSFS_init(argv0) == 0)
		throwPhysfsError("Error initializing PhysFS");
#endif

	// One error (=return 0) turns the whole product to 0
	int er = 1;

	er *= PHYSFS_registerArchiver(&RGSS1_Archiver);
	er *= PHYSFS_registerArchiver(&RGSS2_Archiver);
	er *= PHYSFS_registerArchiver(&RGSS3_Archiver);

	if (er == 0)
		throwPhysfsError("Error registering PhysFS RGSS archiver");

	p = new FileSystemPrivate;
	p->havePathCache = false;
	p->diskCacheEnabled = false;
	p->symlinksAllowed = allowSymlinks;
	p->utf8Aliases = false;

	if (allowSymlinks)
		PHYSFS_permitSymbolicLinks(1);
}

FileSystem::~FileSystem()
{
	delete p;

	if (PHYSFS_deinit() == 0)
		Debug() << "PhyFS failed to deinit.";
}

void FileSystem::addPath(const char *path, const char *mountpoint, bool reload) {
  /* Try the normal mount first */
    int state = PHYSFS_mount(path, mountpoint, 1);
  if (!state) {
    /* If it didn't work, try mounting via a wrapped
     * SDL_RWops */
    PHYSFS_Io *io = createSDLRWIo(path);

    if (io)
      state = PHYSFS_mountIo(io, path, 0, 1);
  }
    if (!state) {
        PHYSFS_ErrorCode err = PHYSFS_getLastErrorCode();
        throw Exception(Exception::PHYSFSError, "Failed to mount %s (%s)", path, PHYSFS_getErrorByCode(err));
    }
    
    if (reload) reloadPathCache();
}

bool FileSystem::addZipAsset(const char *name, const char *mountpoint, bool reload) {
    PHYSFS_Io *io = zipasset::createIo();
    if (!io) {
        Debug() << "zipAsset: could not create PHYSFS_Io";
        return false;
    }

    if (!PHYSFS_mountIo(io, name, mountpoint, 1)) {
        PHYSFS_ErrorCode err = PHYSFS_getLastErrorCode();
        const char *errStr = PHYSFS_getErrorByCode(err);
        Debug() << "zipAsset: mount failed (" << errStr << ")";
#ifdef __ANDROID__
        __android_log_print(ANDROID_LOG_ERROR, "PKSA-Deploy",
                            "ZIPFD mountIo failed: %s", errStr);
#endif
        /* PHYSFS_mountIo() does not destroy the io when it fails. */
        io->destroy(io);
        return false;
    }

    Debug() << "zipAsset: mounted" << name << "from APK asset fd";
    /* Remember the search-path entry so the disk path-cache stamp can tell
     * this virtual mount apart from a real file of the same name. */
    zipasset::setMountName(name);
    if (reload) reloadPathCache();
    return true;
}

void FileSystem::removePath(const char *path, bool reload) {
    
    if (!PHYSFS_unmount(path)) {
        PHYSFS_ErrorCode err = PHYSFS_getLastErrorCode();
        throw Exception(Exception::PHYSFSError, "Failed to unmount %s (%s)", path, PHYSFS_getErrorByCode(err));
    }
    
    if (reload) reloadPathCache();
}

void FileSystem::setUtf8Aliases(bool enable) {
    p->utf8Aliases = enable;
}

void FileSystem::listDir(const char *path, std::vector<std::string> &out) {
    const std::chrono::steady_clock::time_point t0 = std::chrono::steady_clock::now();
    out.clear();

    bool ok = false;
    std::string norm = normalize(path ? path : "", false, false);
    if (norm == ".")
        norm.clear();

    if (path) {
        std::string dir = norm;
        if (p->utf8Aliases) {
            /* Resolve wrong-case / GBK directory components before
             * enumerating; a missing directory simply leaves out empty. */
            ok = fsResolveDirAlias(norm, dir);
        } else {
            ok = true;
        }

        if (ok) {
            std::set<std::string> seen;
            ListDirEnumData data;
            data.out = &out;
            data.seen = &seen;
            data.utf8 = p->utf8Aliases;
            ok = PHYSFS_enumerate(dir.c_str(), listDirEnumCB, &data) != 0;
        }
    }

    if (!ok)
        out.clear();

#ifdef __ANDROID__
    /* docs/14 §4.1: always log, success or not, for the on-device criteria. */
    __android_log_print(ANDROID_LOG_ERROR, "PKSA-Deploy",
                        "listdir %s -> %d", path ? path : "", (int) out.size());
    {
        const uint64_t dt = (uint64_t) std::chrono::duration_cast<std::chrono::nanoseconds>(
            std::chrono::steady_clock::now() - t0).count();
        const uint64_t n = ++gPksaListN;
        const uint64_t total = (gPksaListNs += dt);
        if (n % 20 == 0)
            __android_log_print(ANDROID_LOG_ERROR, "MKXPDBG",
                                "listDir n=%llu avg=%.2fms",
                                (unsigned long long) n, (double) total / 1e6 / (double) n);
    }
#endif
}

struct CacheEnumData {
  FileSystemPrivate *p;
  std::stack<std::vector<std::string> *> fileLists;

#ifdef __APPLE__
  iconv_t nfd2nfc;
  char buf[512];
#endif

  CacheEnumData(FileSystemPrivate *p) : p(p) {
#ifdef __APPLE__
    nfd2nfc = iconv_open("utf-8", "utf-8-mac");
#endif
  }

  ~CacheEnumData() {
#ifdef __APPLE__
    iconv_close(nfd2nfc);
#endif
  }

  /* Converts in-place */
  void toNFC(char *inout) {
#ifdef __APPLE__
    size_t srcSize = strlen(inout);
    size_t bufSize = sizeof(buf);
    char *bufPtr = buf;
    char *inoutPtr = inout;

    /* Reserve room for null terminator */
    --bufSize;

    iconv(nfd2nfc, &inoutPtr, &srcSize, &bufPtr, &bufSize);
    /* Null-terminate */
    *bufPtr = 0;
    strcpy(inout, buf);
#else
    (void)inout;
#endif
  }
};

static PHYSFS_EnumerateCallbackResult cacheEnumCB(void *d, const char *origdir,
                                                  const char *fname) {
  CacheEnumData &data = *static_cast<CacheEnumData *>(d);
  char fullPath[512];

  if (!*origdir)
    snprintf(fullPath, sizeof(fullPath), "%s", fname);
  else
    snprintf(fullPath, sizeof(fullPath), "%s/%s", origdir, fname);

  /* Deal with OSX' weird UTF-8 standards */
  data.toNFC(fullPath);

  std::string mixedCase(fullPath);
  std::string lowerCase = mixedCase;
  strTolower(lowerCase);

  PHYSFS_Stat stat;
  PHYSFS_stat(fullPath, &stat);

  if (stat.filetype == PHYSFS_FILETYPE_DIRECTORY) {
    /* Create a new list for this directory */
    std::vector<std::string> &list = data.p->fileLists[lowerCase];

    /* Iterate over its contents */
    data.fileLists.push(&list);
    PHYSFS_enumerate(fullPath, cacheEnumCB, d);
    data.fileLists.pop();
  } else {
    /* Get the file list for the directory we're currently
     * traversing and append this filename to it */
    std::vector<std::string> &list = *data.fileLists.top();

    std::string lowerFilename(fname);
    strTolower(lowerFilename);
    list.push_back(lowerFilename);

    /* Add the lower -> mixed mapping of the file's full path */
    data.p->pathCache.insert(lowerCase, mixedCase);
  }

  return PHYSFS_ENUM_OK;
}

/* ---- Disk-persistent path cache (SA drop-in overlay, clean-room) ----
 *
 * Upstream rebuilds the case-fold cache with a full PHYSFS_enumerate on
 * every launch (~46k stat calls, seconds on ext4). This overlay persists
 * the lower->mixed map in the game dir's PARENT (writable on Android,
 * and outside the tree the engine scans), and reloads it whenever a
 * cheap freshness stamp still matches.
 *
 * Stamp = FNV-1a over: the mount search path (order included), every
 * directory's (path, sorted entry-name list) inside each directory
 * mount, mtime+size of every archive mount, and the total regular-file
 * count. Name lists catch add/remove/rename exactly and ignore content
 * edits; no directory mtimes are used, so even creating an excluded
 * runtime directory cannot disturb the stamp. Entries are read via
 * readdir d_type (stat only as fallback), so validating the stamp costs
 * a small fraction of a full scan.
 *
 * Runtime-data exclusion: RPG Maker games write saves (Save/),
 * screenshots (截图/) and logs (errorlog*.txt, *.log) inside the game
 * tree on every boot. Those entries are excluded from the stamp digest
 * and the file count (they are still enumerated into the cache itself),
 * so player saves / screenshots / logs never invalidate the cache,
 * while game-data add/remove/rename still does.
 *
 * File layout (little-endian, same-device only):
 *   char[8] magic "MKXPPC01", u32 version, u64 stamp, u32 entryCount,
 *   then per entry: u16 lowerLen, lower bytes, u16 mixedLen, mixed bytes.
 * Any mismatch or read error falls back to a full rescan; an unwritable
 * cache location silently degrades to memory-only mode.
 */

static const char PATH_CACHE_MAGIC[8] = { 'M', 'K', 'X', 'P', 'P', 'C', '0', '1' };
/* v2: stamp switched from dir-mtime digest to excluded-entry name digest */
static const uint32_t PATH_CACHE_VERSION = 2;
static const char *PATH_CACHE_FILENAME = ".mkxp_pathcache.bin";
static const uint32_t PATH_CACHE_MAX_ENTRIES = 2000000;
static const size_t PATH_CACHE_MAX_PATH = 512; /* matches fullPath[512] above */

static uint64_t pathCacheFnv1a(uint64_t h, const void *data, size_t len) {
  const unsigned char *bytes = static_cast<const unsigned char *>(data);
  for (size_t i = 0; i < len; ++i) {
    h ^= bytes[i];
    h *= 0x100000001b3ULL;
  }
  return h;
}

/* Runtime-data exclusion rules (hardcoded on purpose): RPG Maker games
 * write player saves into Save/, screenshots into 截图/, and error logs
 * (errorlog*.txt, *.log) somewhere in the game tree, often on EVERY boot
 * and sometimes after the path-cache scan has finished. Including them
 * in the stamp made the disk cache permanently stale on such games.
 * Directory names compare case-insensitively per path component; 截图
 * has no case, so it matches byte-exact (UTF-8). */
static bool pathCacheCaseEq(const char *a, const char *b) {
  while (*a && *b) {
    if (tolower((unsigned char)*a) != tolower((unsigned char)*b))
      return false;
    ++a;
    ++b;
  }
  return *a == *b;
}

static bool pathCacheHasPrefixCI(const char *s, const char *prefix) {
  while (*prefix) {
    if (!*s || tolower((unsigned char)*s) != tolower((unsigned char)*prefix))
      return false;
    ++s;
    ++prefix;
  }
  return true;
}

static bool pathCacheHasSuffixCI(const char *s, size_t len, const char *suffix) {
  size_t sl = strlen(suffix);
  return len >= sl && pathCacheCaseEq(s + len - sl, suffix);
}

static bool pathCacheIsExcludedDir(const char *name) {
  return pathCacheCaseEq(name, "save") ||
         !strcmp(name, "\xe6\x88\xaa\xe5\x9b\xbe"); /* 截图 */
}

static bool pathCacheIsExcludedFile(const char *name) {
  size_t len = strlen(name);
  if (pathCacheHasSuffixCI(name, len, ".log"))
    return true;
  /* errorlog*.txt (including errorlog.txt itself) */
  return len >= 12 && pathCacheHasPrefixCI(name, "errorlog") &&
         pathCacheHasSuffixCI(name, len, ".txt");
}

/* Walk one directory mount: hash each directory's path plus its SORTED
 * entry-name list (readdir order is not stable), excluding runtime data,
 * and count the surviving regular files. Recurse into subdirectories in
 * sorted order. No mtimes are read here: name lists catch add/remove/
 * rename, ignore content edits, and stay stable when an excluded file or
 * directory is created. Symlinks are skipped; the disk cache is disabled
 * entirely when allowSymlinks is on. */
static bool pathCacheWalkDir(const std::string &absDir, const std::string &rel,
                             uint64_t &hash, uint64_t &fileCount, int depth) {
  if (depth > 64)
    return false;

  DIR *d = opendir(absDir.c_str());
  if (!d)
    return false;

  std::vector<std::string> names;
  std::vector<std::string> subdirs;
  struct dirent *ent;
  while ((ent = readdir(d)) != 0) {
    if (!strcmp(ent->d_name, ".") || !strcmp(ent->d_name, ".."))
      continue;

    int type = DT_UNKNOWN;
#ifdef _DIRENT_HAVE_D_TYPE
    type = ent->d_type;
#endif

    if (type == DT_UNKNOWN) {
      struct stat cst;
      if (lstat((absDir + "/" + ent->d_name).c_str(), &cst)) {
        closedir(d);
        return false;
      }
      if (S_ISDIR(cst.st_mode))
        type = DT_DIR;
      else if (S_ISREG(cst.st_mode))
        type = DT_REG;
      else
        continue; /* symlink / special file: not enumerated by PhysFS either */
    }

    if (type == DT_DIR) {
      if (pathCacheIsExcludedDir(ent->d_name))
        continue;
      names.push_back(ent->d_name);
      subdirs.push_back(ent->d_name);
    } else if (type == DT_REG) {
      if (pathCacheIsExcludedFile(ent->d_name))
        continue;
      names.push_back(ent->d_name);
      ++fileCount;
    }
  }

  closedir(d);

  std::sort(names.begin(), names.end());
  hash = pathCacheFnv1a(hash, rel.data(), rel.size());
  for (size_t i = 0; i < names.size(); ++i)
    hash = pathCacheFnv1a(hash, names[i].data(), names[i].size());

  std::sort(subdirs.begin(), subdirs.end());
  for (size_t i = 0; i < subdirs.size(); ++i) {
    std::string childAbs = absDir + "/" + subdirs[i];
    std::string childRel = rel + "/" + subdirs[i];
    if (!pathCacheWalkDir(childAbs, childRel, hash, fileCount, depth + 1))
      return false;
  }

  return true;
}

static bool pathCacheComputeStamp(uint64_t &stampOut) {
  char **search = PHYSFS_getSearchPath();
  if (!search)
    return false;

  uint64_t hash = 0xcbf29ce484222325ULL;
  uint64_t fileCount = 0;
  bool ok = true;

  for (char **it = search; *it; ++it) {
    /* Mount identity and order matter: later mounts shadow earlier ones */
    hash = pathCacheFnv1a(hash, *it, strlen(*it));

    struct stat st;
    /* docs/12: an APK-asset mount has no real file behind the search-path
     * entry, so stat() cannot identify it. Do this before stat() so a stale
     * copy of the archive name left in the cwd can never mask an APK update.
     * Anything else is still a hard stamp failure (memory-only path cache). */
    if (zipasset::isMountPath(*it)) {
      uint64_t apkStamp = 0;
      if (!zipasset::fingerprint(apkStamp)) {
        ok = false;
        break;
      }
      hash = pathCacheFnv1a(hash, &apkStamp, sizeof(apkStamp));
      continue;
    }

    if (stat(*it, &st)) {
      /* A search-path entry that does not stat (e.g. a mount whose backing
       * file vanished): fall back to the APK fingerprint. Anything else is
       * still a hard stamp failure (memory-only path cache). */
      uint64_t apkStamp = 0;
      if (!zipasset::fingerprint(apkStamp)) {
        ok = false;
        break;
      }
      hash = pathCacheFnv1a(hash, &apkStamp, sizeof(apkStamp));
      continue;
    }

    if (S_ISDIR(st.st_mode)) {
      if (!pathCacheWalkDir(*it, *it, hash, fileCount, 0)) {
        ok = false;
        break;
      }
    } else {
      /* Archive mount: mtime/size covers any internal change */
      hash = pathCacheFnv1a(hash, &st.st_mtime, sizeof(st.st_mtime));
      hash = pathCacheFnv1a(hash, &st.st_size, sizeof(st.st_size));
    }
  }

  PHYSFS_freeList(search);
  if (!ok)
    return false;

  hash = pathCacheFnv1a(hash, &fileCount, sizeof(fileCount));

  stampOut = hash;
  return true;
}

/* Cache lives in the PARENT of the game dir (cwd): writable on Android
 * (.../files) and never part of the scanned game tree itself. */
static std::string pathCacheDiskPath() {
  std::string cwd = mkxp_fs::getCurrentDirectory();
  size_t slash = cwd.find_last_of("/\\");
  if (slash == std::string::npos || slash == 0)
    return std::string();
  return cwd.substr(0, slash) + "/" + PATH_CACHE_FILENAME;
}

static bool pathCacheLoadDisk(const std::string &path, uint64_t stamp,
                              FileSystemPrivate *p) {
  FILE *f = fopen(path.c_str(), "rb");
  if (!f)
    return false;

  bool ok = false;
  uint32_t count = 0;
  do {
    char magic[8];
    uint32_t version;
    uint64_t fileStamp;
    if (fread(magic, 1, 8, f) != 8 || memcmp(magic, PATH_CACHE_MAGIC, 8))
      break;
    if (fread(&version, sizeof(version), 1, f) != 1 || version != PATH_CACHE_VERSION)
      break;
    if (fread(&fileStamp, sizeof(fileStamp), 1, f) != 1 || fileStamp != stamp)
      break;
    if (fread(&count, sizeof(count), 1, f) != 1 || count > PATH_CACHE_MAX_ENTRIES)
      break;

    bool entriesOk = true;
    for (uint32_t i = 0; i < count; ++i) {
      uint16_t lowerLen, mixedLen;
      if (fread(&lowerLen, sizeof(lowerLen), 1, f) != 1 || lowerLen > PATH_CACHE_MAX_PATH) {
        entriesOk = false;
        break;
      }
      std::string lower(lowerLen, '\0');
      if (lowerLen && fread(&lower[0], 1, lowerLen, f) != lowerLen) {
        entriesOk = false;
        break;
      }
      if (fread(&mixedLen, sizeof(mixedLen), 1, f) != 1 || mixedLen > PATH_CACHE_MAX_PATH) {
        entriesOk = false;
        break;
      }
      std::string mixed(mixedLen, '\0');
      if (mixedLen && fread(&mixed[0], 1, mixedLen, f) != mixedLen) {
        entriesOk = false;
        break;
      }
      p->pathCache.insert(lower, mixed);
    }
    if (!entriesOk)
      break;
    ok = true;
  } while (false);

  fclose(f);

  if (!ok) {
    p->pathCache.clear();
    return false;
  }

  Debug() << "pathCache: loaded" << count << "entries from disk";
  return true;
}

/* Rebuild the per-directory lower-case file lists from the loaded map.
 * BoostHash is a std::map, so iteration (and thus each list) is sorted
 * deterministically. Empty directories get an empty list on demand in
 * openRead(), same as after a fresh scan. */
static void pathCacheRebuildFileLists(FileSystemPrivate *p) {
  p->fileLists.clear();
  p->fileLists[""];
  for (BoostHash<std::string, std::string>::const_iterator it = p->pathCache.cbegin();
       it != p->pathCache.cend(); ++it) {
    const std::string &lower = it->first;
    size_t slash = lower.find_last_of('/');
    if (slash == std::string::npos)
      p->fileLists[""].push_back(lower);
    else
      p->fileLists[lower.substr(0, slash)].push_back(lower.substr(slash + 1));
  }
}

static void pathCacheSaveDisk(const std::string &path, uint64_t stamp,
                              FileSystemPrivate *p) {
  std::string tmpPath = path + ".tmp";
  FILE *f = fopen(tmpPath.c_str(), "wb");
  if (!f) {
    Debug() << "pathCache: disk cache unwritable, staying memory-only";
    return;
  }

  uint32_t count = 0;
  for (BoostHash<std::string, std::string>::const_iterator it = p->pathCache.cbegin();
       it != p->pathCache.cend(); ++it)
    ++count;

  bool ok = true;
  ok = ok && fwrite(PATH_CACHE_MAGIC, 1, 8, f) == 8;
  ok = ok && fwrite(&PATH_CACHE_VERSION, sizeof(PATH_CACHE_VERSION), 1, f) == 1;
  ok = ok && fwrite(&stamp, sizeof(stamp), 1, f) == 1;
  ok = ok && fwrite(&count, sizeof(count), 1, f) == 1;

  for (BoostHash<std::string, std::string>::const_iterator it = p->pathCache.cbegin();
       ok && it != p->pathCache.cend(); ++it) {
    /* Check before the uint16 cast: a >65535-byte path would otherwise wrap
     * to a small length and silently write a truncated entry that the stamp
     * cannot detect. */
    if (it->first.size() > PATH_CACHE_MAX_PATH ||
        it->second.size() > PATH_CACHE_MAX_PATH) {
      ok = false;
      break;
    }
    uint16_t lowerLen = static_cast<uint16_t>(it->first.size());
    uint16_t mixedLen = static_cast<uint16_t>(it->second.size());
    ok = ok && fwrite(&lowerLen, sizeof(lowerLen), 1, f) == 1;
    ok = ok && fwrite(it->first.data(), 1, lowerLen, f) == lowerLen;
    ok = ok && fwrite(&mixedLen, sizeof(mixedLen), 1, f) == 1;
    ok = ok && fwrite(it->second.data(), 1, mixedLen, f) == mixedLen;
  }

  ok = ok && !ferror(f);
  fclose(f);

  /* Atomic replace: a crash mid-write never corrupts the good cache */
  if (ok && !rename(tmpPath.c_str(), path.c_str())) {
    Debug() << "pathCache: wrote" << count << "entries to disk";
  } else {
    remove(tmpPath.c_str());
    Debug() << "pathCache: disk write failed, staying memory-only";
  }
}

/* Fill the UTF-8 -> raw alias map from the path cache. One pass over ~46k
 * entries (~6k non-ASCII) at startup instead of a directory scan per open. */
static void buildGbkAliasCache(FileSystemPrivate *p) {
	std::lock_guard<std::mutex> lock(gGbkAliasCacheLock);
	gGbkAliasCache.clear();
	for (BoostHash<std::string, std::string>::const_iterator it = p->pathCache.cbegin();
	     it != p->pathCache.cend(); ++it) {
		const std::string &raw = it->second;
		if (!fsHasNonAscii(raw)) continue;
		std::string utf8;
		if (!fsGbkToUtf8(raw.c_str(), utf8)) continue;
		strTolower(utf8);
		gGbkAliasCache[utf8] = raw;
	}
}

void FileSystem::createPathCache(bool diskCache) {
  /* A symlinked tree can change behind our back without touching any
   * directory mtime we hash, so keep those memory-only. */
  p->diskCacheEnabled = diskCache && !p->symlinksAllowed;
  p->diskCachePath.clear();

  uint64_t stamp = 0;
  bool stampOk = false;

  if (p->diskCacheEnabled) {
    try {
      std::string cachePath = pathCacheDiskPath();
      stampOk = !cachePath.empty() && pathCacheComputeStamp(stamp);
      if (stampOk) {
        p->diskCachePath = cachePath;
        if (pathCacheLoadDisk(cachePath, stamp, p)) {
          pathCacheRebuildFileLists(p);
          p->havePathCache = true;
          buildGbkAliasCache(p);
          return;
        }
        Debug() << "pathCache: disk cache stale or missing, rescanning";
      }
    } catch (...) {
      /* No usable parent dir or stamp walk failed: memory-only */
      p->diskCachePath.clear();
      stampOk = false;
    }
  }

  CacheEnumData data(p);
  data.fileLists.push(&p->fileLists[""]);
  PHYSFS_enumerate("", cacheEnumCB, &data);

  p->havePathCache = true;
  buildGbkAliasCache(p);

  if (stampOk && !p->diskCachePath.empty())
    pathCacheSaveDisk(p->diskCachePath, stamp, p);
}

void FileSystem::reloadPathCache() {
    if (!p->havePathCache) return;
    
    p->fileLists.clear();
    p->pathCache.clear();
    createPathCache(p->diskCacheEnabled);
}

struct FontSetsCBData {
  FileSystemPrivate *p;
  SharedFontState *sfs;
};

static PHYSFS_EnumerateCallbackResult fontSetEnumCB(void *data, const char *dir,
                                                    const char *fname) {
  FontSetsCBData *d = static_cast<FontSetsCBData *>(data);

  /* Only consider filenames with font extensions */
  const char *ext = findExt(fname);

  if (!ext)
    return PHYSFS_ENUM_OK;

  char lowExt[8];
  size_t i;

  for (i = 0; i < sizeof(lowExt) - 1 && ext[i]; ++i)
    lowExt[i] = tolower(ext[i]);
  lowExt[i] = '\0';

  if (strcmp(lowExt, "ttf") && strcmp(lowExt, "otf"))
    return PHYSFS_ENUM_OK;

  char filename[512];
  snprintf(filename, sizeof(filename), "%s/%s", dir, fname);

  PHYSFS_File *handle = PHYSFS_openRead(filename);

  if (!handle)
    return PHYSFS_ENUM_ERROR;

  SDL_RWops ops;
  initReadOps(handle, ops, false);

  d->sfs->initFontSetCB(ops, filename);

  SDL_RWclose(&ops);

  return PHYSFS_ENUM_OK;
}

/* Basically just a case-insensitive search
 * for the folder "Fonts"... */
static PHYSFS_EnumerateCallbackResult
findFontsFolderCB(void *data, const char *, const char *fname) {
  size_t i = 0;
  char buffer[512];
  const char *s = fname;

  while (*s && i < sizeof(buffer))
    buffer[i++] = tolower(*s++);

  buffer[i] = '\0';

  if (strcmp(buffer, "fonts") == 0)
    PHYSFS_enumerate(fname, fontSetEnumCB, data);

  return PHYSFS_ENUM_OK;
}

void FileSystem::initFontSets(SharedFontState &sfs) {
  FontSetsCBData d = {p, &sfs};

  PHYSFS_enumerate("", findFontsFolderCB, &d);
}

struct OpenReadEnumData {
  FileSystem::OpenHandler &handler;
  SDL_RWops ops;

  /* The filename (without directory) we're looking for */
  const char *filename;
  size_t filenameN;

  /* Original-case directory of the request. PhysFS is case sensitive and
   * the path cache lowercases the request; aliased (GBK) entries are opened
   * by their raw archive path, so the directory may not be lowercased. */
  std::string origDir;

  /* Enable GBK->UTF-8 entry-name fallback (zip mounts only). */
  bool utf8Aliases;

  /* Optional hash to translate full filepaths
   * (used with path cache) */
  BoostHash<std::string, std::string> *pathTrans;

  /* Number of files we've attempted to read and parse */
  size_t matchCount;
  bool stopSearching;

  /* In case of a PhysFS error, save it here so it
   * doesn't get changed before we get back into our code */
  const char *physfsError;

  OpenReadEnumData(FileSystem::OpenHandler &handler, const char *filename,
                   size_t filenameN,
                   BoostHash<std::string, std::string> *pathTrans)
      : handler(handler), filename(filename), filenameN(filenameN),
        utf8Aliases(false), pathTrans(pathTrans), matchCount(0),
        stopSearching(false), physfsError(0) {}
};

static PHYSFS_EnumerateCallbackResult
openReadEnumCB(void *d, const char *dirpath, const char *filename) {
  OpenReadEnumData &data = *static_cast<OpenReadEnumData *>(d);

  if (data.stopSearching)
    return PHYSFS_ENUM_STOP;

  /* Match the request against this entry name. When the archive stores the
   * name as GBK bytes, also try its GBK->UTF-8 spelling. */
  std::string matched;
  bool usedAlias = false;
  if (!fsMatchEntryName(filename, data.filename, data.filenameN,
                        data.pathTrans != 0, data.utf8Aliases,
                        matched, usedAlias))
    return PHYSFS_ENUM_OK;

  std::string fullPath;
  if (usedAlias) {
    /* Open the raw archive path. The candidate is the raw (possibly GBK)
     * entry name, so the path cache is the only place that also knows the
     * archive's *directory* spelling: a request like "graphics/Faces/x.png"
     * must still resolve when the archive stores "Graphics/Faces/x.png". */
    if (data.pathTrans) {
      std::string key = *dirpath ? std::string(dirpath) + "/" + filename
                                 : std::string(filename);
      if (data.pathTrans->contains(key))
        fullPath = (*data.pathTrans)[key];
    }
    if (fullPath.empty())
      fullPath = data.origDir.empty() ?
                 std::string(filename) : data.origDir + "/" + filename;
  } else {
    if (!*dirpath)
      fullPath.assign(filename);
    else
      fullPath = std::string(dirpath) + "/" + filename;

    /* If the path cache is active, translate from lower case
     * to mixed case path */
    if (data.pathTrans)
      fullPath = (*data.pathTrans)[fullPath];
  }

  PHYSFS_File *phys = PHYSFS_openRead(fullPath.c_str());

  if (!phys && usedAlias) {
    /* Original-case dir may differ from the archive's spelling; retry via a
     * fresh alias resolution (basename-only, same directory). */
    std::string raw;
    if (fsResolveUtf8Alias(fullPath, raw))
      phys = PHYSFS_openRead(raw.c_str());
  }

  if (!phys) {
    /* Failing to open this file here means there must
     * be a deeper rooted problem somewhere within PhysFS.
     * Just abort alltogether. */
    data.stopSearching = true;
    data.physfsError = PHYSFS_getErrorByCode(PHYSFS_getLastErrorCode());

    return PHYSFS_ENUM_ERROR;
  }
  initReadOps(phys, data.ops, false);

  const char *ext = findExt(matched.c_str());

  if (data.handler.tryRead(data.ops, ext))
    data.stopSearching = true;

  ++data.matchCount;
  return PHYSFS_ENUM_OK;
}

void FileSystem::openRead(OpenHandler &handler, const char *filename) {
  std::string filename_nm = normalize(filename, false, false);

  /* Keep the request's original-case directory for the GBK alias path:
   * PhysFS is case sensitive and the path cache lowercases `buffer` below. */
  std::string origDir;
  {
    size_t slash = filename_nm.find_last_of('/');
    if (slash != std::string::npos)
      origDir = filename_nm.substr(0, slash);
  }

  char buffer[512];
  size_t len = strcpySafe(buffer, filename_nm.c_str(), sizeof(buffer), -1);
  char *delim;

  if (p->havePathCache)
    for (size_t i = 0; i < len; ++i)
      buffer[i] = tolower(buffer[i]);

  /* Find the deliminator separating directory and file name */
  for (delim = buffer + len; delim > buffer; --delim)
    if (*delim == '/')
      break;

  const bool root = (delim == buffer);

  const char *file = buffer;
  const char *dir = "";

  if (!root) {
    /* Cut the buffer in half so we can use it
     * for both filename and directory path */
    *delim = '\0';
    file = delim + 1;
    dir = buffer;
  }
  size_t fileN = len + buffer - delim - !root;
  /* slim packs ship WebP in place of PNG, but RGSS/Essentials frequently
   * request an explicit raster extension ("x.png"). Match by basename so
   * such a request resolves to the same-named ".webp" asset (the enum
   * callback accepts any extension once the basename prefix matches). */
  {
    const char *dot = strrchr(file, '.');
    if (dot && dot != file) {
      const char *e = dot + 1;
      if (!strcmp(e, "png") || !strcmp(e, "jpg") || !strcmp(e, "jpeg") ||
          !strcmp(e, "bmp") || !strcmp(e, "gif"))
        fileN = (size_t)(dot - file);
    }
  }
  OpenReadEnumData data(handler, file, fileN,
                        p->havePathCache ? &p->pathCache : 0);
  data.origDir = origDir;
  data.utf8Aliases = p->utf8Aliases;

  if (p->havePathCache) {
    /* Get the list of files contained in this directory
     * and manually iterate over them */
    const std::vector<std::string> &fileList = p->fileLists[dir];

    for (size_t i = 0; i < fileList.size(); ++i)
      openReadEnumCB(&data, dir, fileList[i].c_str());
  } else {
    PHYSFS_enumerate(dir, openReadEnumCB, &data);
  }

  if (data.physfsError)
    throw Exception(Exception::PHYSFSError, "PhysFS: %s", data.physfsError);

  if (data.matchCount == 0) {
#ifdef __ANDROID__
    __android_log_print(ANDROID_LOG_ERROR, "MKXPDBG", "openRead NO MATCH '%s' (dir='%s')", filename, dir);
#endif
    throw Exception(Exception::NoFileError, "%s", filename);
  }
}

void FileSystem::openReadRaw(SDL_RWops &ops, const char *filename,
                             bool freeOnClose) {
  const std::chrono::steady_clock::time_point t0 = std::chrono::steady_clock::now();

  std::string norm = normalize(filename, 0, 0);
  PHYSFS_File *handle = PHYSFS_openRead(norm.c_str());

  if (!handle && p->utf8Aliases) {
    std::string raw;
    if (fsResolveUtf8Alias(norm, raw))
      handle = PHYSFS_openRead(raw.c_str());
  }

  if (!handle)
    throw Exception(Exception::NoFileError, "%s", filename);

  initReadOps(handle, ops, freeOnClose);
  {
    const uint64_t dt = (uint64_t) std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now() - t0).count();
    const uint64_t n = ++gPksaOpenN;
    const uint64_t total = (gPksaOpenNs += dt);
    if (n % 50 == 0)
      __android_log_print(ANDROID_LOG_ERROR, "MKXPDBG",
                          "openRead n=%llu avg=%.2fms",
                          (unsigned long long) n, (double) total / 1e6 / (double) n);
  }
    return;
}

std::string FileSystem::normalize(const char *pathname, bool preferred,
                            bool absolute) {
    return filesystemImpl::normalizePath(pathname, preferred, absolute);
}

bool FileSystem::exists(const char *filename) {
  std::string norm = normalize(filename, false, false);
  if (PHYSFS_exists(norm.c_str()))
    return true;

  if (!p->utf8Aliases)
    return false;

  std::string raw;
  if (!fsResolveUtf8Alias(norm, raw))
    return false;

  return PHYSFS_exists(raw.c_str()) != 0;
}

const char *FileSystem::desensitize(const char *filename) {
  std::string fn_lower(filename);
    
  std::transform(fn_lower.begin(), fn_lower.end(), fn_lower.begin(), [](unsigned char c){
      return std::tolower(c);
  });
  if (p->havePathCache && p->pathCache.contains(fn_lower))
    return p->pathCache[fn_lower].c_str();
  return filename;
}
