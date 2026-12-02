# pksa_probe6.rb - report camera (display_x/y) and viewport so screen<->tile
# mapping can be computed exactly.
if !$PKSA_PROBE6
  $PKSA_PROBE6 = true
  Thread.new do
    loop do
      begin
        if defined?($game_map) && $game_map && defined?($game_player) && $game_player
          dx = ($game_map.display_x rescue -1)
          dy = ($game_map.display_y rescue -1)
          px = $game_player.x
          py = $game_player.y
          sw = (Graphics.width rescue -1)
          sh = (Graphics.height rescue -1)
          begin
            File.open("pksa_probe.txt", "a") do |f|
              f.write("CAM map=#{$game_map.map_id} player=#{px},#{py} display=#{dx},#{dy} " \
                      "screen=#{sw}x#{sh} tileLeft=#{dx / 32.0} tileTop=#{dy / 32.0}\n")
            end
          rescue Exception
          end
        end
      rescue Exception
      end
      sleep 3
    end
  end
end