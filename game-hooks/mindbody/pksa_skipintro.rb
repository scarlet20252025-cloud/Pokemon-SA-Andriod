# pksa_skipintro.rb - deterministically skip the blocking text/credits splash
# pages that play before the modular title screen.
#
# History: the first implementation only waited in a thread for `Scene_Intro`
# to be defined before prepending.  Preloads run before the game scripts, so on
# some launches the splash had already started by the time the thread attached
# (observed regression).  Here the class is created *now* and prepended
# immediately; later `class Scene_Intro` re-openings (stock script and the MODTS
# plugin) mutate the same class object, so the prepend stays in front and
# `super` reaches the final method body.
#
# Rollback: set $PKSA_SKIPINTRO_DISABLE = true in another preload, or remove
# this file from mkxp.json's preloadScript list.
if !$PKSA_SKIPINTRO
  $PKSA_SKIPINTRO = true
  begin
    class Scene_Intro; end

    module PksaSkipIntro
      def main
        @pksa_skip_intro_splash = true
        r = super
        @pksa_skip_intro_splash = false
        r
      end

      def cyclePics
        return nil if @pksa_skip_intro_splash
        super
      end
    end

    Scene_Intro.prepend(PksaSkipIntro) unless Scene_Intro.ancestors.include?(PksaSkipIntro)

    begin
      File.open("pksa_probe.txt", "a") do |f|
        f.puts "SKIPINTRO installed (prepend at preload)"
      end
    rescue Exception
    end
  rescue Exception
  end
end