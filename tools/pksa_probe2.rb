# pksa_probe2.rb - diagnostic: dump live Sprite objects near the player.
# Writes class, bitmap size, zoom, position, visibility every 2s.
if !$PKSA_PROBE2
  $PKSA_PROBE2 = true
  Thread.new do
    loop do
      begin
        if defined?($game_player) && $game_player && defined?($game_map) && $game_map
          px = $game_player.x
          py = $game_player.y
          rows = []
          ObjectSpace.each_object(Sprite) do |s|
            begin
              b = s.bitmap
              next if b.nil?
              w = b.width
              h = b.height
              next if w < 96 && h < 96
              rows << "#{s.class} bmp=#{w}x#{h} zoom=#{s.zoom_x.round(2)}/#{s.zoom_y.round(2)} " \
                      "xy=#{s.x}/#{s.y} oy=#{s.oy} vis=#{s.visible}"
            rescue Exception
            end
          end
          head = "map=#{$game_map.map_id} player=#{px},#{py} sprites=#{rows.size}\n"
          begin
            File.open("pksa_probe.txt", "a") do |f|
              f.write(head)
              rows.first(40).each { |r| f.write("  #{r}\n") }
            end
          rescue Exception
          end
        end
      rescue Exception
      end
      sleep 2
    end
  end
end