# pksa_skipintro.rb - PKSA port stub.
#
# The upstream hook skipped Pokemon SA's Scene_Intro splash by prepending
# main/cyclePics. Mind & Body drives its own intro from a different scene, and
# the prepend left it waiting forever, so this file is intentionally inert.
if !$PKSA_SKIPINTRO
  $PKSA_SKIPINTRO = true
end
