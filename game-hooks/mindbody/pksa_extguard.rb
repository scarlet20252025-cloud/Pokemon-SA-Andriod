# pksa_extguard.rb - PKSA port stub.
#
# The upstream hook hid extended-layer tilemap sprites whose src_rect fell
# outside their bitmap (Pokemon SA's "long wooden plank" bug). Mind & Body uses
# MakerStudio too, but hiding those sprites breaks its map layers, so this file
# is intentionally inert for this port.
if !$PKSA_EXTGUARD
  $PKSA_EXTGUARD = true
end
