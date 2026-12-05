# pksa_guard_z.rb
#
# The Overworld Shadows EX plugin (script.rb:95, called from its update) assigns
# a z value that overflows int32 after the app has been in the background for a
# while:
#
#   RangeError: integer 2604143336 too big to convert to `int'
#
# mkxp then pops the game's bug dialog and gameplay stops. Clamp the value to
# the int32 range instead of letting the exception escape: the shadow may render
# at the wrong depth for a frame, but the game keeps running.
#
# Loaded through mkxp.json preloadScript, so it runs before the game scripts.

if defined?(Sprite)
  class Sprite
    unless method_defined?(:pksa_z_eq_without_overflow) || private_method_defined?(:pksa_z_eq_without_overflow)
      alias_method :pksa_z_eq_without_overflow, :z=

      def z=(value)
        if value.is_a?(Integer)
          value = 2147483647 if value > 2147483647
          value = -2147483648 if value < -2147483648
        end
        pksa_z_eq_without_overflow(value)
      end
    end
  end
end