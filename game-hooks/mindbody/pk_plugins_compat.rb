# ============================================================================
# pk_plugins_compat.rb —— 让 PluginManager.findDirectory 在发行版里不再需要
#                          Plugins/ 文件夹的内容
#
# ── 问题 ────────────────────────────────────────────────────────────────────
# Essentials 的 PluginManager 有**两套**「某插件装了没」的查询：
#
#     installed?(name)     → 查注册表（来自 Data/PluginScripts.rxdata）   ✔ 发行版可用
#     findDirectory(name)  → 扫 Plugins/*/meta.txt                    ✘ 发行版没有这个目录
#
# 而 Essentials 自己的注释就写着发行时该删掉 Plugins/：
#     "The Plugins folder should be deleted when the game is released."
# 也就是说 findDirectory 在发行版里注定面对一个不存在的目录。它的实现是：
#     Dir.get("Plugins").each { |dir| ... }
# 而 Essentials 的 Dir.get 内部会先 Dir.chdir：
#     FileTests:11    self.chdir(dir) do ... end
# ⇒ 目录不在就抛 Errno::ENOENT。
#
# 后果不是「返回 nil」，而是**整个插件脚本中途崩掉、后面的代码一行都不执行**。
# 实测（PKSA-final，2026-10-15）：
#     Error in Plugin: [Advanced Items - Field Moves]
#     Exception: Errno::ENOENT
#     Message: No such file or directory @ dir_chdir - Plugins
#     Backtrace: FileTests:11 `chdir' → PluginManager:679 `findDirectory'
#                → [Advanced Items - Field Moves] 05_Animation Handler.rb:30
# 而那个文件的第 32 行正是 `def can_run?`（Rock Climb 跑步热修），
# 第 30 行崩了 ⇒ 第 32 行永远不执行 ⇒ 功能静默消失（不报错、只是不对）。
#
# ── 修法 ────────────────────────────────────────────────────────────────────
# 把 findDirectory 包一层（prepend 到 PluginManager 的单例类）：
#     ① 先调原实现（它还没被定义时跳过，免得 `super` 抛 NoMethodError）；
#        Plugins/ 不在就吞掉 Errno::ENOENT
#     ② 原实现给不出目录时，**回落到注册表**：installed? 说装了，就返回一个
#        路径形状的占位串（与「带骨架的 Plugins/」下的真实返回值逐字相同）
#
# 为什么返回占位串是安全的：全工程 7 处 findDirectory 调用**全部**是
#     if PluginManager.findDirectory("Following Pokemon EX")
# 这种真值判断（"Following Pokemon EX" 6 处、"v20.1 Hotfixes" 1 处），
# 没有任何一处使用返回的路径。占位串只用来通过 `if`。
#
# ── 为什么可以在这里就先建 PluginManager 模块 ────────────────────────────────
# preloadScript 在所有游戏脚本之前执行，此时 PluginManager 还没定义。这里主动
# 建一个**空模块**并把补丁 prepend 上去。之后 Essentials 的
#     module PluginManager ... def self.findDirectory ... end
# 是**重新打开**同一个模块：新方法定义在单例类上，而 prepend 进去的模块在祖先链
# 里更靠前 ⇒ 我们的版本优先，`super` 照样能走到 Essentials 的原实现。
#
# 已核实：Scripts.rxdata 里 PluginManager 之前（流偏移 < 17724）**没有任何脚本**
# 引用它，所以「提前建一个空模块」不会让别处的 `defined?(PluginManager)` 走进
# 错误分支（那 14 处都在很后面的脚本里，那时真方法早就定义好了）。
# ============================================================================

module PluginManager
  module PkFindDirectoryCompat
    def findDirectory(name)
      dir = nil
      # ① 先走原实现。只有当 Essentials 真的在单例类上定义过 findDirectory 时才调，
      #    否则 `super` 会抛 NoMethodError（我们是在它之前就被 prepend 上去的）。
      #    用 instance_methods(false) 只看「直接定义在单例类上」的方法，
      #    这样不会把我们自己算进去。
      if PluginManager.singleton_class.instance_methods(false).include?(:findDirectory)
        dir = begin
                super
              rescue Errno::ENOENT, Errno::ENOTDIR
                # Plugins/ 不在（Dir.get → Dir.chdir 抛错）。等价于「扫不到 → 没有」。
                nil
              end
      end
      return dir if dir
      # ② 回落到注册表 —— 这才是发行版该用的判据。
      return nil if !respond_to?(:installed?) || !installed?(name)
      "Plugins/#{name}"
    end
  end
end

PluginManager.singleton_class.send(:prepend, PluginManager::PkFindDirectoryCompat)
