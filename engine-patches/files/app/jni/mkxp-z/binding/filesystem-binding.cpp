/*
 ** filesystem-binding.cpp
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

#include "src/config.h"

#include "binding-util.h"

#include "filesystem.h"
#include "sharedstate.h"
#include "src/util/util.h"

#if RAPI_FULL > 187
#include "ruby/encoding.h"
#include "ruby/intern.h"
#else
#include "intern.h"
#endif

#if RAPI_MAJOR >= 2
#include <ruby/thread.h>
#endif

static void fileIntFreeInstance(void *inst) {
    SDL_RWops *ops = static_cast<SDL_RWops *>(inst);
    if (!ops)
        return;

    SDL_RWclose(ops);
    SDL_FreeRW(ops);
}

#if RAPI_FULL > 187
DEF_TYPE_CUSTOMFREE(FileInt, fileIntFreeInstance);
#else
DEF_ALLOCFUNC_CUSTOMFREE(FileInt, fileIntFreeInstance);
#endif

static VALUE fileIntForPath(const char *path, bool rubyExc) {
    SDL_RWops *ops = SDL_AllocRW();
    
    try {
        shState->fileSystem().openReadRaw(*ops, path);
    } catch (const Exception &e) {
        SDL_FreeRW(ops);
        
        if (rubyExc)
            raiseRbExc(e);
        else
            throw e;
    }
    
    VALUE klass = rb_const_get(rb_cObject, rb_intern("FileInt"));
    
    VALUE obj = rb_obj_alloc(klass);
    
    setPrivateData(obj, ops);
    
    return obj;
}

#if RAPI_MAJOR >= 2
typedef struct {
    SDL_RWops *ops;
    void *dst;
    int length;
} fileIntReadCbArgs;

void call_RWread_cb(fileIntReadCbArgs *args) {
    SDL_RWread(args->ops, args->dst, 1, args->length);
}
#endif

RB_METHOD(fileIntRead) {
    
    int length = -1;
    rb_get_args(argc, argv, "|i", &length RB_ARG_END);
    
    SDL_RWops *ops = getPrivateData<SDL_RWops>(self);
    
    if (length == -1) {
        Sint64 cur = SDL_RWtell(ops);
        Sint64 end = SDL_RWseek(ops, 0, SEEK_END);
        
        // Sometimes SDL_RWseek will fail for no reason
        // with encrypted archives, so let's just ask
        // for the size up front
        if (end < 0)
            end = ops->size(ops);
        
        length = end - cur;
        SDL_RWseek(ops, cur, SEEK_SET);
    }
    
    if (length == 0)
        return Qnil;
    
    VALUE data = rb_str_new(0, length);
    
    
    
#if RAPI_MAJOR >= 2
    fileIntReadCbArgs cbargs {ops, RSTRING_PTR(data), length};
    rb_thread_call_without_gvl([](void* args) -> void* {
        call_RWread_cb((fileIntReadCbArgs*)args);
        return 0;
    }, (void*)&cbargs, 0, 0);
#else
    SDL_RWread(ops, RSTRING_PTR(data), 1, length);
#endif

    return data;
}

RB_METHOD(fileIntClose) {
    RB_UNUSED_PARAM;

    /* IO#close is idempotent: a second close (or the GC free that follows an
     * explicit one) must be a no-op, not a "No instance data" exception.
     * Read the raw slot instead of getPrivateData(), which raises on NULL. */
#if RAPI_FULL > 187
    SDL_RWops *ops = static_cast<SDL_RWops *>(RTYPEDDATA_DATA(self));
#else
    SDL_RWops *ops = static_cast<SDL_RWops *>(DATA_PTR(self));
#endif
    if (!ops)
        return Qnil;

    SDL_RWclose(ops);
    SDL_FreeRW(ops);
    /* Do not let a later method call or free() touch the closed handle. */
    setPrivateData(self, (void *) NULL);

    return Qnil;
}

RB_METHOD(fileIntRewind) {
    RB_UNUSED_PARAM;

    /* CRuby implements IO#rewind on the file descriptor, so FileInt has to
     * forward it to the RWops; scripts rewind after probing a header. */
    SDL_RWops *ops = getPrivateData<SDL_RWops>(self);
    if (SDL_RWseek(ops, 0, SEEK_SET) < 0)
        rb_raise(rb_eIOError, "invalid seek position");

    return INT2FIX(0);
}

RB_METHOD(fileIntGetByte) {
    RB_UNUSED_PARAM;
    
    SDL_RWops *ops = getPrivateData<SDL_RWops>(self);
    
    unsigned char byte;
    size_t result = SDL_RWread(ops, &byte, 1, 1);
    
    return (result == 1) ? rb_fix_new(byte) : Qnil;
}

RB_METHOD(fileIntBinmode) {
    RB_UNUSED_PARAM;
    
    return Qnil;
}

/* Ruby's IO methods (pos/pos=/seek/eof?/size) assume a real file descriptor;
 * FileInt is a PHYSFS-backed SDL_RWops wrapper, so they all raised
 * IOError "closed stream". scripts call file.pos= when probing OGG length
 * (getPlayTime2) right after BGM starts (docs/12 §12). Implement them on the
 * RWops. */
RB_METHOD(fileIntPos) {
    SDL_RWops *ops = getPrivateData<SDL_RWops>(self);

    long long pos = SDL_RWtell(ops); // Will return -1 if it doesn't work
    return LL2NUM(pos);
}

RB_METHOD(fileIntSetPos) {
    /* mkxp's custom rb_get_args only supports o/S/s/z/f/i/b/n (see
     * binding-util.cpp); "L" raised rb_eFatal "invalid argument specifier L".
     * Take a VALUE and use NUM2LL so offsets > 2 GB stay possible. */
    VALUE posVal;
    rb_get_args(argc, argv, "o", &posVal RB_ARG_END);
    long long pos = NUM2LL(posVal);

    SDL_RWops *ops = getPrivateData<SDL_RWops>(self);
    if (pos < 0 || SDL_RWseek(ops, pos, SEEK_SET) < 0)
        rb_raise(rb_eIOError, "invalid seek position");

    return LL2NUM(pos);
}

RB_METHOD(fileIntSeek) {
    VALUE offsetVal;
    int whence = 0;
    rb_get_args(argc, argv, "o|i", &offsetVal, &whence RB_ARG_END);
    long long offset = NUM2LL(offsetVal);

    int sdlWhence = SEEK_SET;
    if (whence == 1)
        sdlWhence = SEEK_CUR;
    else if (whence == 2)
        sdlWhence = SEEK_END;

    SDL_RWops *ops = getPrivateData<SDL_RWops>(self);
    if (SDL_RWseek(ops, offset, sdlWhence) < 0)
        rb_raise(rb_eIOError, "invalid seek position");

    return INT2FIX(0); // Ruby IO#seek returns 0
}

RB_METHOD(fileIntEof) {
    RB_UNUSED_PARAM;

    SDL_RWops *ops = getPrivateData<SDL_RWops>(self);
    Sint64 pos = SDL_RWtell(ops);
    Sint64 size = SDL_RWsize(ops);

    return (size >= 0 && pos >= size) ? Qtrue : Qfalse;
}

RB_METHOD(fileIntSize) {
    RB_UNUSED_PARAM;

    SDL_RWops *ops = getPrivateData<SDL_RWops>(self);
    return LL2NUM(SDL_RWsize(ops));
}

VALUE
kernelLoadDataInt(const char *filename, bool rubyExc, bool raw) {
    //rb_gc_start();

    VALUE port = fileIntForPath(filename, rubyExc);
    VALUE result;
    if (!raw) {
        VALUE marsh = rb_const_get(rb_cObject, rb_intern("Marshal"));

        // FIXME need to catch exceptions here with begin rescue
        VALUE data = fileIntRead(0, 0, port);
        result = rb_funcall2(marsh, rb_intern("load"), 1, &data);
    } else {
        result = fileIntRead(0, 0, port);
    }

    rb_funcall2(port, rb_intern("close"), 0, NULL);

    return result;
}

RB_METHOD(kernelLoadData) {
    RB_UNUSED_PARAM;
    
    VALUE filename;
    VALUE raw;
    rb_scan_args(argc, argv, "11", &filename, &raw);
    SafeStringValue(filename);
    
    bool rawv;
    rb_bool_arg(raw, &rawv);
    return kernelLoadDataInt(RSTRING_PTR(filename), true, rawv);
}

RB_METHOD(kernelSaveData) {
    RB_UNUSED_PARAM;
    
    VALUE obj;
    VALUE filename;
    
    rb_get_args(argc, argv, "oS", &obj, &filename RB_ARG_END);
    
    VALUE file = rb_file_open_str(filename, "wb");
    
    VALUE marsh = rb_const_get(rb_cObject, rb_intern("Marshal"));
    
    VALUE v[] = {obj, file};
    rb_funcall2(marsh, rb_intern("dump"), ARRAY_SIZE(v), v);
    
    rb_io_close(file);
    
    return Qnil;
}
#if RAPI_FULL > 187
#if RAPI_FULL < 270
static VALUE stringForceUTF8(VALUE arg)
#else
static VALUE stringForceUTF8(RB_BLOCK_CALL_FUNC_ARGLIST(arg, callback_arg))
#endif
{
    if (RB_TYPE_P(arg, RUBY_T_STRING) && ENCODING_IS_ASCII8BIT(arg))
        rb_enc_associate_index(arg, rb_utf8_encindex());
    
    return arg;
}

#if RAPI_FULL < 270
static VALUE customProc(VALUE arg, VALUE proc) {
    VALUE obj = stringForceUTF8(arg);
    obj = rb_funcall2(proc, rb_intern("call"), 1, &obj);
    
    return obj;
}
#endif

RB_METHOD(_marshalLoad) {
    RB_UNUSED_PARAM;
#if RAPI_FULL < 270
    VALUE port, proc = Qnil;
    rb_get_args(argc, argv, "o|o", &port, &proc RB_ARG_END);
#else
    VALUE port;
    rb_get_args(argc, argv, "o", &port RB_ARG_END);
#endif
    
    VALUE utf8Proc;
#if RAPI_FULL < 270
    if (NIL_P(proc))
        
        utf8Proc = rb_proc_new(RUBY_METHOD_FUNC(stringForceUTF8), Qnil);
    else
        utf8Proc = rb_proc_new(RUBY_METHOD_FUNC(customProc), proc);
#else
    utf8Proc = rb_proc_new(stringForceUTF8, Qnil);
#endif
    
    VALUE marsh = rb_const_get(rb_cObject, rb_intern("Marshal"));
    
    VALUE v[] = {port, utf8Proc};
    return rb_funcall2(marsh, rb_intern("_mkxp_load_alias"), ARRAY_SIZE(v), v);
}
#endif

/* SA drop-in zip mount (docs/11): PhysFS-backed helpers for the built-in
 * FileTest/File.open shim (binding-mri.cpp). The game probes data with real
 * filesystem calls (safeExists?, pbGetFileChar); when the game folder is a
 * mounted zip these must fall back to the virtual filesystem. For a normal
 * extracted game folder the "." mount mirrors the cwd, so behavior and
 * results are unchanged. */
RB_METHOD(systemPhysExists) {
    RB_UNUSED_PARAM;
    VALUE path;
    rb_get_args(argc, argv, "o", &path RB_ARG_END);
    SafeStringValue(path);

    try {
        return shState->fileSystem().exists(RSTRING_PTR(path)) ? Qtrue : Qfalse;
    } catch (...) {
        return Qfalse;
    }
}

RB_METHOD(systemPhysOpenRead) {
    RB_UNUSED_PARAM;
    VALUE path;
    rb_get_args(argc, argv, "o", &path RB_ARG_END);
    SafeStringValue(path);

    return fileIntForPath(RSTRING_PTR(path), true);
}

/* SA drop-in zip mount (docs/14 §4.1): directory listing for the
 * FileTest/File.open/Dir.glob shim. Returns the direct child names (files and
 * directories, no path) as UTF-8 strings; a missing path, a file, or a broken
 * archive yields []. FileSystem::listDir() does the GBK decoding and the
 * wrong-case directory resolution, and logs every call as
 * "PKSA-Deploy: listdir <path> -> N". */
RB_METHOD(systemListDir) {
    RB_UNUSED_PARAM;
    VALUE path;
    rb_get_args(argc, argv, "o", &path RB_ARG_END);
    SafeStringValue(path);

    std::vector<std::string> names;
    shState->fileSystem().listDir(RSTRING_PTR(path), names);

    VALUE ary = rb_ary_new_capa(static_cast<long>(names.size()));
    for (size_t i = 0; i < names.size(); ++i) {
#if RAPI_FULL > 187
        rb_ary_push(ary, rb_utf8_str_new(names[i].data(),
                                         static_cast<long>(names[i].size())));
#else
        rb_ary_push(ary, rb_str_new(names[i].data(),
                                    static_cast<long>(names[i].size())));
#endif
    }

    return ary;
}

void fileIntBindingInit() {
    VALUE klass = rb_define_class("FileInt", rb_cIO);
#if RAPI_FULL > 187
    rb_define_alloc_func(klass, classAllocate<&FileIntType>);
#else
    rb_define_alloc_func(klass, FileIntAllocate);
#endif
    
    _rb_define_method(klass, "read", fileIntRead);
    _rb_define_method(klass, "getbyte", fileIntGetByte);
#if RAPI_FULL <= 187
    // Ruby doesn't see this as an initialized stream,
    // so either that has to be fixed or necessary
    // IO functions have to be overridden
    rb_define_alias(klass, "getc", "getbyte");
#endif
    /* Override IO's fd-based methods for the RWops-backed FileInt. */
    _rb_define_method(klass, "pos", fileIntPos);
    _rb_define_method(klass, "pos=", fileIntSetPos);
    _rb_define_method(klass, "seek", fileIntSeek);
    _rb_define_method(klass, "rewind", fileIntRewind);
    _rb_define_method(klass, "eof?", fileIntEof);
    _rb_define_method(klass, "size", fileIntSize);
    _rb_define_method(klass, "binmode", fileIntBinmode);
    _rb_define_method(klass, "close", fileIntClose);
    
    _rb_define_module_function(rb_mKernel, "load_data", kernelLoadData);
    _rb_define_module_function(rb_mKernel, "save_data", kernelSaveData);
    
#if RAPI_FULL > 187
    /* We overload the built-in 'Marshal::load()' function to silently
     * insert our utf8proc that ensures all read strings will be
     * UTF-8 encoded */
    VALUE marsh = rb_const_get(rb_cObject, rb_intern("Marshal"));
    rb_define_alias(rb_singleton_class(marsh), "_mkxp_load_alias", "load");
    _rb_define_module_function(marsh, "load", _marshalLoad);
#endif

    /* SA drop-in zip mount (docs/11): helpers for the FileTest/File.open
     * shim evaluated by binding-mri.cpp. */
    VALUE sysmod = rb_define_module("System");
    _rb_define_module_function(sysmod, "exists?", systemPhysExists);
    _rb_define_module_function(sysmod, "open_read", systemPhysOpenRead);
    _rb_define_module_function(sysmod, "listdir", systemListDir);
}
