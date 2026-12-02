# pksa_skipintro.rb - skip the blocking text/credits splash pages that play
# before the modular title screen.
#
# Background (decrypted script dump, line numbers from the local dump):
#   Modular_Title_Screen_000_Scripts_Scene_Intro.rb.rb
#     main          17-40 : transition, cry lookup, cyclePics (28), check_path
#                           (29), ModularTitleScreen.new/playBGM/intro (32-36),
#                           menu loop update (38)
#     cyclePics     96-115: for each IntroEventScene::SPLASH_IMAGES (3 pages):
#                           fade in  (104-107, "(FADE_TICKS/20.0)" s = 0.4 s)
#                           hold     (108,     "SECONDS_PER_SPLASH"  = 2.0 s)
#                           fade out (109-112, 0.4 s)  -> 2.8 s/page, 8.4 s
#   UI_SplashesAndTitleScreen.rb 4/10/12: SPLASH_IMAGES = splash1..3,
#     SECONDS_PER_SPLASH = 2, FADE_TICKS = 8.  The three PNGs are pure text
#     pages (engine credits, SA credits, "free fan work, do not resell").
#
# What this patch does:
#   * prepends PksaSkipIntro to Scene_Intro;
#   * our `main` sets @pksa_skip_intro_splash and calls the stock main through
#     super, so everything else (cry, ModularTitleScreen, BGM, intro animation,
#     the Input::C menu loop) runs exactly as before;
#   * our `cyclePics` returns immediately while that flag is set, so the three
#     splash pages are never loaded, drawn or waited on;
#   * logs one "SKIPINTRO active" line to pksa_probe.txt (same file the other
#     PKSA probes use) so the patch can be verified at runtime.
#
# Why a placeholder class:
#   preloadScript runs before the script pack, so Scene_Intro does not exist
#   yet.  We create an empty class object with that name at preload time and
#   prepend the module right away.  The real definitions (stock
#   UI_SplashesAndTitleScreen, then the "Modular Title Screen" plugin loaded by
#   PluginManager via eval(..., TOPLEVEL_BINDING)) reopen the same class
#   object, so the prepended methods stay first in the ancestor chain and
#   `super` reaches whichever `main`/`cyclePics` was defined last.  A
#   background thread also waits (up to 120 s) for Scene_Intro as a fallback
#   in case the placeholder could not be created.
#
# Safety / rollback:
#   * every setup step is wrapped in begin/rescue; on any error the patch is
#     simply not installed and the stock intro runs (game must never block);
#   * idempotent: $PKSA_SKIPINTRO guard plus an ancestors check;
#   * rollback: remove "pksa_skipintro.rb" from mkxp.json "preloadScript"
#     (or set $PKSA_SKIPINTRO_DISABLE = true from another preload) and
#     relaunch.  Nothing is written to the game data.
if !$PKSA_SKIPINTRO
  $PKSA_SKIPINTRO = true

  module PksaSkipIntro
    # Entry point: keep the flag set for the whole stock main() call only.
    def main
      skip = true
      begin
        skip = false if defined?($PKSA_SKIPINTRO_DISABLE) && $PKSA_SKIPINTRO_DISABLE
      rescue Exception
        skip = true
      end
      @pksa_skip_intro_splash = skip
      if skip && !$PKSA_SKIPINTRO_LOGGED
        $PKSA_SKIPINTRO_LOGGED = true
        begin
          File.open("pksa_probe.txt", "a") do |f|
            f.puts("SKIPINTRO active fr=#{Graphics.frame_count} rate=#{Graphics.frame_rate}")
          end
        rescue Exception
        end
      end
      super
    ensure
      @pksa_skip_intro_splash = false
    end

    # The splash pages: no-op while main() is running, stock behaviour
    # otherwise (nothing else in the game calls cyclePics).
    def cyclePics
      return nil if @pksa_skip_intro_splash
      super
    end
  end

  # Deterministic path: create the class object early and prepend immediately.
  begin
    if !defined?(Scene_Intro)
      Object.const_set(:Scene_Intro, Class.new)
    end
    if Scene_Intro.is_a?(Class) && !Scene_Intro.ancestors.include?(PksaSkipIntro)
      Scene_Intro.prepend(PksaSkipIntro)
    end
  rescue Exception
  end

  # Fallback path: wait for the class (preloads run before the script pack).
  # Thread creation itself is rescued too: a TypeError/NotImplementedError here
  # must never abort the preload (the placeholder path already patched the class).
  begin
    Thread.new do
      begin
        waited = 0.0
        while waited < 120.0
          break if defined?(Scene_Intro) && Scene_Intro.is_a?(Class)
          sleep 0.01
          waited += 0.01
        end
        if defined?(Scene_Intro) && Scene_Intro.is_a?(Class) &&
           !Scene_Intro.ancestors.include?(PksaSkipIntro)
          Scene_Intro.prepend(PksaSkipIntro)
          begin
            File.open("pksa_probe.txt", "a") do |f|
              f.puts("SKIPINTRO installed fr=#{Graphics.frame_count}")
            end
          rescue Exception
          end
        end
      rescue Exception
      end
    end
  rescue Exception
  end
end