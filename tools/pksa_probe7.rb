# pksa_probe7.rb - dump TilemapRenderer bridge tiles (id/z/src_rect/screen xy).
if !$PKSA_PROBE7
  $PKSA_PROBE7 = true
  Thread.new do
    loop do
      begin
        if defined?($game_map) && $game_map && defined?(TilemapRenderer)
          r = nil
          ObjectSpace.each_object(TilemapRenderer) { |o| r = o; break }
          if r && r.respond_to?(:instance_variable_get)
            tiles = r.instance_variable_get(:@tiles)
            if tiles
              rows = []
              count = 0
              tiles.each do |col|
                col.each do |triple|
                  triple.each do |t|
                    next if t.nil? || t.disposed?
                    next if !t.bridge
                    count += 1
                    next if rows.size >= 40
                    sr = t.src_rect
                    rows << format("BR tile_id=%d xy=%d,%d z=%d src=%d,%d,%dx%d vis=%s anim=%s",
                                   t.tile_id, t.x, t.y, t.z, sr.x, sr.y, sr.width, sr.height,
                                   t.visible.to_s, t.animated.to_s)
                  end
                end
              end
              File.open("pksa_probe.txt", "a") do |f|
                f.write("BRIDGE count=#{count}\n")
                rows.each { |s| f.write("  #{s}\n") }
              end
            end
          end
        end
      rescue Exception
      end
      sleep 4
    end
  end
end