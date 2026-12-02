# pksa_probe.rb - temporary diagnostic preload (map id + tile ids near player)
if !$PKSA_PROBE
  $PKSA_PROBE = true
  Thread.new do
    loop do
      begin
        if defined?($game_map) && $game_map && defined?($game_player) && $game_player
          mid = $game_map.map_id
          px = $game_player.x
          py = $game_player.y
          rows = []
          (-2..2).each do |dy|
            cols = []
            (0..2).each do |l|
              begin
                cols << $game_map.data[px, py + dy, l].to_i
              rescue Exception
                cols << -1
              end
            end
            rows << "y#{py + dy}:#{cols.join('/')}"
          end
          line = "map=#{mid} x=#{px} y=#{py} #{rows.join(' ')} fr=#{Graphics.frame_count}\n"
          begin
            File.open("pksa_probe.txt", "a") { |f| f.write(line) }
          rescue Exception
          end
        end
      rescue Exception
      end
      sleep 1
    end
  end
end