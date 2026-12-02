/*
** sharedstate.cpp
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

#include "sharedstate.h"

#include "util.h"
#include "filesystem.h"
#include "zipassetio.h"
#include "graphics.h"
#include "input.h"
#include "audio.h"
#include "glstate.h"
#include "shader.h"
#include "texpool.h"
#include "font.h"
#include "eventthread.h"
#include "gl-util.h"
#include "global-ibo.h"
#include "quad.h"
#include "binding.h"
#include "exception.h"
#include "sharedmidistate.h"

#include <unistd.h>
#include <stdio.h>
#include <string>
#include <chrono>

#ifdef __ANDROID__
#include <android/log.h>
#define PKSA_LOGE(...) __android_log_print(ANDROID_LOG_ERROR, "PKSA-Deploy", __VA_ARGS__)
#else
#define PKSA_LOGE(...) do { } while (0)
#endif

SharedState *SharedState::instance = 0;
int SharedState::rgssVersion = 0;
static GlobalIBO *_globalIBO = 0;

static const char *gameArchExt()
{
	if (rgssVer == 1)
		return ".rgssad";
	else if (rgssVer == 2)
		return ".rgss2a";
	else if (rgssVer == 3)
		return ".rgss3a";

	assert(!"unreachable");
	return 0;
}

struct SharedStatePrivate
{
	void *bindingData;
	SDL_Window *sdlWindow;
	Scene *screen;

	FileSystem fileSystem;

	EventThread &eThread;
	RGSSThreadData &rtData;
	Config &config;

	SharedMidiState midiState;

	Graphics graphics;
	Input input;
	Audio audio;

	GLState _glState;

	ShaderSet shaders;

	TexPool texPool;

	SharedFontState fontState;
	Font *defaultFont;

	TEX::ID globalTex;
	int globalTexW, globalTexH;
	bool globalTexDirty;

	TEXFBO gpTexFBO;

	TEXFBO atlasTex;

	Quad gpQuad;

	unsigned int stampCounter;
    
    std::chrono::time_point<std::chrono::steady_clock> startupTime;

	SharedStatePrivate(RGSSThreadData *threadData)
	    : bindingData(0),
	      sdlWindow(threadData->window),
	      fileSystem(threadData->argv0, threadData->config.allowSymlinks),
	      eThread(*threadData->ethread),
	      rtData(*threadData),
	      config(threadData->config),
	      midiState(threadData->config),
	      graphics(threadData),
	      input(*threadData),
	      audio(*threadData),
	      _glState(threadData->config),
	      fontState(threadData->config),
	      stampCounter(0)
	{
        
        startupTime = std::chrono::steady_clock::now();
        
		/* Shaders have been compiled in ShaderSet's constructor */
		if (gl.ReleaseShaderCompiler)
			gl.ReleaseShaderCompiler();

		std::string archPath = config.execName + gameArchExt();

		/* Check if a game archive exists */
		FILE *tmp = fopen(archPath.c_str(), "rb");
		if (tmp)
		{
			fileSystem.addPath(archPath.c_str());
			fclose(tmp);
		}

		/* SA drop-in no-copy mount (docs/12): the shell kept assets/game.zip
		 * inside the APK and passed its fd window in through DeployActivity.
		 * Only active when the shell wrote "zipMountIo": true, so the docs/11
		 * copied-zip path below stays byte-for-byte unchanged otherwise. */
		const bool zipAssetMount = config.zipMountIo && zipasset::active();

		/* SA drop-in zip mount (docs/11): when GAME_PATH was an archive,
		 * config.gameFolder holds the zip path. Mount the writable cwd first
		 * (bootstrap Game.ini/mkxp.json, saves and dev overrides win) and the
		 * archive second (lowest priority). A normal directory game keeps the
		 * original single-mount behavior. */
		const bool gameFolderIsArchive =
			!config.gameFolder.empty() &&
			mkxp_fs::fileExists(config.gameFolder.c_str());

		if (zipAssetMount) {
			fileSystem.addPath(".");
			const bool mounted = fileSystem.addZipAsset("game.zip");
			if (mounted) {
				/* Saves/patches must still land on real storage, never in the
				 * APK. "." is the writable cwd (files/game). */
				if (!PHYSFS_setWriteDir(".")) {
					PKSA_LOGE("ZIPFD setWriteDir failed: %s",
					          PHYSFS_getErrorByCode(PHYSFS_getLastErrorCode()));
				}
				PKSA_LOGE("ZIPFD mount ok: offset=%lld length=%lld (no copy)",
				          (long long) zipasset::source().offset,
				          (long long) zipasset::length());
			} else {
				/* Fail closed: leave a marker so the shell uses the proven
				 * copy path on the next launch, and try an old copied zip if
				 * one is still around. */
				FILE *flag = fopen(".pksa_fd_attempt", "wb");
				if (flag)
					fclose(flag);
				PKSA_LOGE("ZIPFD mount failed; falling back");
				if (mkxp_fs::fileExists("game.zip"))
					fileSystem.addPath("game.zip");
				else
					throw Exception(Exception::PHYSFSError,
						"zipMountIo: failed to mount the APK asset and no game.zip fallback exists");
			}
			/* Zip entries are GBK-named in the author's package; enable the
			 * UTF-8 request alias fallback only in zip modes (docs/11). */
			fileSystem.setUtf8Aliases(true);

			/* Hard end-to-end invariant: a mounted archive without the script
			 * database is useless ("Unable to open Data/Scripts.rxdata"). Fail
			 * closed and keep the attempt marker so the next launch falls back
			 * instead of booting into the title with no data. */
			if (mounted) {
				PHYSFS_File *scripts = PHYSFS_openRead("Data/Scripts.rxdata");
				if (!scripts) {
					FILE *flag = fopen(".pksa_fd_attempt", "wb");
					if (flag)
						fclose(flag);
					PKSA_LOGE("ZIPFD mount ok but Data/Scripts.rxdata unreadable; failing closed");
					throw Exception(Exception::PHYSFSError,
						"zipMountIo: mounted APK asset but Data/Scripts.rxdata is missing");
				}
				PHYSFS_close(scripts);
				/* All init checks passed; main.cpp disarms the shell marker
				 * after SharedState::initInstance() returns. */
				zipasset::markMounted();
			}
		} else if (gameFolderIsArchive) {
			fileSystem.addPath(".");
			fileSystem.addPath(config.gameFolder.c_str());
			/* Zip entries are GBK-named in the author's package; enable the
			 * UTF-8 request alias fallback only in this mode (docs/11). */
			fileSystem.setUtf8Aliases(true);
		} else {
			fileSystem.addPath(".");
		}

		for (size_t i = 0; i < config.rtps.size(); ++i)
			fileSystem.addPath(config.rtps[i].c_str());

		if (config.pathCache)
			fileSystem.createPathCache(config.pathCacheDisk);

		fileSystem.initFontSets(fontState);

		globalTexW = 128;
		globalTexH = 64;

		globalTex = TEX::gen();
		TEX::bind(globalTex);
		TEX::setRepeat(false);
		TEX::setSmooth(false);
		TEX::allocEmpty(globalTexW, globalTexH);
		globalTexDirty = false;

		TEXFBO::init(gpTexFBO);
		/* Reuse starting values */
		TEXFBO::allocEmpty(gpTexFBO, globalTexW, globalTexH);
		TEXFBO::linkFBO(gpTexFBO);

		/* RGSS3 games will call setup_midi, so there's
		 * no need to do it on startup */
		if (rgssVer <= 2)
			midiState.initIfNeeded(threadData->config);

		/* The shell's attempt marker is disarmed by main.cpp only after this
		 * whole constructor and SharedState::initInstance() returned; a crash
		 * anywhere up to there leaves it in place (docs/12). */
	}

	~SharedStatePrivate()
	{
		TEX::del(globalTex);
		TEXFBO::fini(gpTexFBO);
		TEXFBO::fini(atlasTex);
	}
};

void SharedState::initInstance(RGSSThreadData *threadData)
{
	/* This section is tricky because of dependencies:
	 * SharedState depends on GlobalIBO existing,
	 * Font depends on SharedState existing */

	rgssVersion = threadData->config.rgssVersion;
    
	_globalIBO = new GlobalIBO();
	_globalIBO->ensureSize(1);

	SharedState::instance = 0;
	Font *defaultFont = 0;

	try
	{
		SharedState::instance = new SharedState(threadData);
		Font::initDefaults(instance->p->fontState);
		defaultFont = new Font();
	}
	catch (const Exception &exc)
	{
		delete _globalIBO;
		delete SharedState::instance;
		delete defaultFont;

		throw exc;
	}

	SharedState::instance->p->defaultFont = defaultFont;
}

void SharedState::finiInstance()
{
	delete SharedState::instance->p->defaultFont;

	delete SharedState::instance;

	delete _globalIBO;
}

void SharedState::setScreen(Scene &screen)
{
	p->screen = &screen;
}

#define GSATT(type, lower) \
	type SharedState :: lower() const \
	{ \
		return p->lower; \
	}

GSATT(void*, bindingData)
GSATT(SDL_Window*, sdlWindow)
GSATT(Scene*, screen)
GSATT(FileSystem&, fileSystem)
GSATT(EventThread&, eThread)
GSATT(RGSSThreadData&, rtData)
GSATT(Config&, config)
GSATT(Graphics&, graphics)
GSATT(Input&, input)
GSATT(Audio&, audio)
GSATT(GLState&, _glState)
GSATT(ShaderSet&, shaders)
GSATT(TexPool&, texPool)
GSATT(Quad&, gpQuad)
GSATT(SharedFontState&, fontState)
GSATT(SharedMidiState&, midiState)

void SharedState::setBindingData(void *data)
{
	p->bindingData = data;
}

void SharedState::ensureQuadIBO(size_t minSize)
{
	_globalIBO->ensureSize(minSize);
}

GlobalIBO &SharedState::globalIBO()
{
	return *_globalIBO;
}

void SharedState::bindTex()
{
	TEX::bind(p->globalTex);

	if (p->globalTexDirty)
	{
		TEX::allocEmpty(p->globalTexW, p->globalTexH);
		p->globalTexDirty = false;
	}
}

void SharedState::ensureTexSize(int minW, int minH, Vec2i &currentSizeOut)
{
	if (minW > p->globalTexW)
	{
		p->globalTexDirty = true;
		p->globalTexW = findNextPow2(minW);
	}

	if (minH > p->globalTexH)
	{
		p->globalTexDirty = true;
		p->globalTexH = findNextPow2(minH);
	}

	currentSizeOut = Vec2i(p->globalTexW, p->globalTexH);
}

TEXFBO &SharedState::gpTexFBO(int minW, int minH)
{
	bool needResize = false;

	if (minW > p->gpTexFBO.width)
	{
		p->gpTexFBO.width = findNextPow2(minW);
		needResize = true;
	}

	if (minH > p->gpTexFBO.height)
	{
		p->gpTexFBO.height = findNextPow2(minH);
		needResize = true;
	}

	if (needResize)
	{
		TEX::bind(p->gpTexFBO.tex);
		TEX::allocEmpty(p->gpTexFBO.width, p->gpTexFBO.height);
	}

	return p->gpTexFBO;
}

void SharedState::requestAtlasTex(int w, int h, TEXFBO &out)
{
	TEXFBO tex;

	if (w == p->atlasTex.width && h == p->atlasTex.height)
	{
		tex = p->atlasTex;
		p->atlasTex = TEXFBO();
	}
	else
	{
		TEXFBO::init(tex);
		TEXFBO::allocEmpty(tex, w, h);
		TEXFBO::linkFBO(tex);
	}

	out = tex;
}

void SharedState::releaseAtlasTex(TEXFBO &tex)
{
	/* No point in caching an invalid object */
	if (tex.tex == TEX::ID(0))
		return;

	TEXFBO::fini(p->atlasTex);

	p->atlasTex = tex;
}

void SharedState::checkShutdown()
{
	if (!p->rtData.rqTerm)
		return;

	p->rtData.rqTermAck.set();
	p->texPool.disable();
	scriptBinding->terminate();
}

void SharedState::checkReset()
{
	if (!p->rtData.rqReset)
		return;

	p->rtData.rqReset.clear();
	scriptBinding->reset();
}

Font &SharedState::defaultFont() const
{
	return *p->defaultFont;
}

unsigned long long SharedState::runTime() {
    if (!p) return 0;
    const auto now = std::chrono::steady_clock::now();
    return std::chrono::duration_cast<std::chrono::microseconds>(now - p->startupTime).count();
}

unsigned int SharedState::genTimeStamp()
{
	return p->stampCounter++;
}

SharedState::SharedState(RGSSThreadData *threadData)
{
	p = new SharedStatePrivate(threadData);
	p->screen = p->graphics.getScreen();
}

SharedState::~SharedState()
{
	delete p;
}
