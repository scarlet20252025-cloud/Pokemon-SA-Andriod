# pksa_probe3.rb - dump pictures + sprites whose EFFECTIVE size is large.
if !$PKSA_PROBE3
  $PKSA_PROBE3 = true
  Thread.new do
    loop do
      begin
        if defined?($game_player) && $game_player && defined?($game_map) && $game_map
          rows = []
          begin
            if defined?($game_screen) && $game_screen && $game_screen.respond_to?(:pictures)
              $game_screen.pictures.each do |pic|
                next if pic.nil?
                rows << "PICTURE name=#{pic.name} x=#{pic.x} y=#{pic.y} " \
                        "zoom=#{pic.zoom_x.round(2)}/#{pic.zoom_y.round(2)} " \
                        "op=#{pic.opacity} origin=#{pic.origin}"
              end
            end
          rescue Exception
          end
          ObjectSpace.each_object(Sprite) do |s|
            begin
              b = s.bitmap
              next if b.nil?
              ew = (b.width * s.zoom_x).abs
              eh = (b.height * s.zoom_y).abs
              next if ew < 200 && eh < 320
              next if s.class.to_s == "Sprite_Character" && eh < 600
              rows << "SPRITE #{s.class} bmp=#{b.width}x#{b.height} " \
                      "zoom=#{s.zoom_x.round(2)}/#{s.zoom_y.round(2)} " \
                      "eff=#{ew.round}/#{eh.round} xy=#{s.x}/#{s.y} vis=#{s.visible}"
            rescue Exception
            end
          end
          head = "map=#{$game_map.map_id} player=#{$game_player.x},#{$game_player.y} n=#{rows.size}\n"
          begin
            File.open("pksa_probe.txt", "a") do |f|
              f.write(head)
              rows.first(30).each { |r| f.write("  #{r}\n") }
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