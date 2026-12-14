# mb_pbs_bootstrap.rb - PKSA port helper.
#
# The deploy build serves the game from inside the APK's game.zip. Ruby's plain
# File.readlines() does not see zip-mounted files (it opens the real path), and
# the Idite boss plugin reads PBS/boss_stats.txt at load time. Materialise that
# data file in the working directory before the game scripts run.
if !$MB_PBS_BOOTSTRAP
  $MB_PBS_BOOTSTRAP = true
  begin
    unless File.exist?("PBS/boss_stats.txt")
      Dir.mkdir("PBS") unless File.directory?("PBS")
      File.open("PBS/boss_stats.txt", "wb") do |f|
        f.write("#-------------------------------------\n" \
                "# Custom Stat lines for \"X\" Pokemon\n" \
                "# Format:\n" \
                "# POKEMON,HP,Atk,Def,SpAtk,SpDef,Spe\n" \
                "# TAKE NOTE!! These are different from how Essentials\n" \
                "# Normally handles stats. This is to make it easier on us.\n" \
                "#-------------------------------------\n")
      end
    end
  rescue Exception
  end
end
