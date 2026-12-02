# pksa_probe4.rb - dump map events (id/name/xy/graphic/tile/priority) near player.
if !$PKSA_PROBE4
  $PKSA_PROBE4 = true
  Thread.new do
    loop do
      begin
        if defined?($game_map) && $game_map && defined?($game_player) && $game_player
          px = $game_player.x
          py = $game_player.y
          lines = []
          begin
            $game_map.events.each do |id, ev|
              next if ev.nil?
              begin
                cn = (ev.character_name rescue "")
                tid = (ev.tile_id rescue -1)
                pri = (ev.priority_type rescue -1)
                lines << "ev#{id} #{ev.name} xy=#{ev.x},#{ev.y} chr=#{cn} tile=#{tid} pri=#{pri}"
              rescue Exception
              end
            end
          rescue Exception
          end
          begin
            File.open("pksa_probe.txt", "a") do |f|
              f.write("map=#{$game_map.map_id} player=#{px},#{py} events=#{lines.size}\n")
              lines.first(80).each { |l| f.write("  #{l}\n") }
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