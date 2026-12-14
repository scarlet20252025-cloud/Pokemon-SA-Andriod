# pksa_extguard.rb - hide MakerStudio extended-layer sprites whose src_rect
# falls outside their bitmap (the "long wooden plank" bug: out-of-range tile_id
# 1620.. yields a negative-height quad that smears the tileset's last row).
if !$PKSA_EXTGUARD
  $PKSA_EXTGUARD = true
  Thread.new do
    # Wait for the renderer class to exist (preloads run before scripts).
    300.times do
      break if defined?(TilemapRenderer)
      sleep 0.1
    end
    if defined?(TilemapRenderer)
      module PksaExtGuard
        def setup_extended_sprite_bitmap(sprite, tile_id, map, tile_data = nil)
          r = super
          begin
            bmp = sprite.bitmap
            if bmp && !bmp.disposed?
              sr = sprite.src_rect
              bad = sr.height <= 0 || sr.width <= 0 ||
                    sr.y + sr.height > bmp.height ||
                    sr.x + sr.width > bmp.width
              if bad
                sprite.bitmap = nil
                sprite.visible = false
                if !$PKSA_EXTGUARD_LOGGED
                  $PKSA_EXTGUARD_LOGGED = true
                  begin
                    File.open("pksa_probe.txt", "a") do |f|
                      f.write("EXTGUARD hid tile_id=#{tile_id} src=#{sr.x},#{sr.y},#{sr.width}x#{sr.height} bmp=#{bmp.width}x#{bmp.height}\n")
                    end
                  rescue Exception
                  end
                end
              end
            end
          rescue Exception
          end
          r
        end
      end
      TilemapRenderer.prepend(PksaExtGuard)
      begin
        File.open("pksa_probe.txt", "a") { |f| f.write("EXTGUARD installed\n") }
      rescue Exception
      end
    end
  end
end