# pksa_probe5.rb - report tileset identity/size and max tile id used by the map.
if !$PKSA_PROBE5
  $PKSA_PROBE5 = true
  Thread.new do
    done = false
    loop do
      begin
        if !done && defined?($game_map) && $game_map
          mid = $game_map.map_id
          tid = ($game_map.map.tileset_id rescue -1)
          tsname = ""
          tsh = -1
          begin
            tss = load_data("Data/Tilesets.rxdata")
            tsname = tss[tid].tileset_name.to_s
          rescue Exception
          end
          begin
            tsh = RPG::Cache.tileset(tsname).height
          rescue Exception
          end
          maxid = 0
          begin
            w = $game_map.width
            h = $game_map.height
            data = $game_map.data
            (0...h).each do |y|
              (0...w).each do |x|
                3.times do |l|
                  v = data[x, y, l].to_i
                  maxid = v if v > maxid
                end
              end
            end
          rescue Exception
          end
          File.open("pksa_probe.txt", "a") do |f|
            f.write("MAPID=#{mid} tileset_id=#{tid} name=#{tsname} height=#{tsh} " \
                    "tiles=#{(tsh / 32) * 8} maxTileId=#{maxid} needTiles=#{maxid - 384 + 1}\n")
          end
          done = true
        end
      rescue Exception
      end
      sleep 3
    end
  end
end