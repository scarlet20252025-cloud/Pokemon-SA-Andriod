# pksa_probe8.rb - Essentials TilemapRenderer diagnostics:
#  * Bitmap.max_size / tileset mega? / which method owns refresh_tile_z
#  * sample the suspicious tile ids: priority, bridge, z, src_rect
if !$PKSA_PROBE8
  $PKSA_PROBE8 = true
  Thread.new do
    shown = false
    loop do
      begin
        if !shown && defined?($game_map) && $game_map && defined?(TilemapRenderer)
          lines = []
          begin
            lines << "DIAG max_size=#{Bitmap.max_size}"
          rescue Exception
            lines << "DIAG max_size=?"
          end
          begin
            lines << "DIAG wrap_max=#{TilemapRenderer::TilesetWrapper::MAX_TEX_SIZE}"
          rescue Exception
          end
          begin
            ts = pbGetTileset($game_map.tileset_name)
            lines << "DIAG tileset=#{$game_map.tileset_name} #{ts.width}x#{ts.height} mega=#{ts.mega?}" if ts
          rescue Exception
            lines << "DIAG tileset=#{$game_map.tileset_name} (load failed)"
          end
          begin
            loc = TilemapRenderer.instance_method(:refresh_tile_z).source_location
            lines << "DIAG refresh_tile_z from=#{loc.inspect}"
          rescue Exception
          end
          begin
            lines << "DIAG makerstudio=#{MakerStudio::ENABLED.inspect}" if defined?(MakerStudio::ENABLED)
          rescue Exception
          end
          # sample tiles near the plank
          begin
            r = nil
            ObjectSpace.each_object(TilemapRenderer) { |o| r = o; break }
            if r
              tiles = r.instance_variable_get(:@tiles)
              if tiles
                want = {}
                tiles.each do |col|
                  col.each do |triple|
                    triple.each do |t|
                      next if t.nil? || t.disposed?
                      tid = t.tile_id
                      next if tid.nil?
                      next if tid < 380
                      next unless (1220..1250).cover?(tid) || (460..485).cover?(tid)
                      key = [tid, t.bridge, t.priority, t.z]
                      next if want[key]
                      want[key] = true
                      sr = t.src_rect
                      lines << format("DIAG tile id=%d bridge=%s pri=%s z=%s src=%d,%d,%dx%d xy=%d,%d",
                                      tid, t.bridge.inspect, t.priority.inspect, t.z.inspect,
                                      sr.x, sr.y, sr.width, sr.height, t.x, t.y)
                    end
                  end
                end
              end
            end
          rescue Exception
          end
          begin
            File.open("pksa_probe.txt", "a") { |f| lines.each { |l| f.write(l + "\n") } }
          rescue Exception
          end
          shown = true
        end
      rescue Exception
      end
      sleep 4
    end
  end
end