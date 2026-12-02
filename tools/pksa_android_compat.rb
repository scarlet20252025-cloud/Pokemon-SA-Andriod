# -*- coding: utf-8 -*-
#===============================================================================
# pksa_android_compat.rb —— 安卓 zip 只读挂载下的 Ruby 文件系统兼容层
#
# 背景（docs/11、docs/12）
# -----------------------
# 游戏数据以 zip 形式只读挂载（PhysFS），可写目录只有 files/game 下那十几个
# bootstrap 文件。引擎自带的 zipMount shim 只做了两件事：
#     FileTest.exist? / File.exist?   → 真实 FS 找不到时回退 System.exists?
#     File.open 只读模式              → 真实 FS ENOENT 时回退 System.open_read
# 其余 Ruby 文件 API 仍然只看真实 FS，于是游戏里大量「探测资源是否存在 /
# 枚举目录 / 读文件」的代码在 zip 模式下会静默降级或直接抛 Errno::ENOENT。
#
# 本脚本在 preload 阶段（所有游戏脚本之前）给这些 API 补上 zip 回退：
#   * File.file? / File.directory? / FileTest.* / Dir.exist?
#   * File.mtime / File.size
#   * File.read / File.binread / File.readlines / IO.read
#   * File.delete / File.rename（对 zip 内条目变成只读 no-op，不抛）
#   * Dir.chdir（zip 内目录用虚拟 cwd；块结束后恢复）
#   * Dir.glob / Dir[] / Dir.entries / Dir.foreach / Dir.children
#   * File.open 写模式：父目录不存在时自动 mkdir -p
#   * File.exist? / FileTest.exist? 结果缓存（pbResolveBitmap 每次探测都走这里）
#
# 重要
# ----
# 1) 目录枚举依赖引擎新增的 System.listdir（PHYSFS_enumerate 绑定）。没有它
#    也能工作：Dir.glob 返回空数组而不是抛异常，功能降级但不崩。docs/16
#    给了 C++ 绑定草案。
# 2) 幂等：只安装一次，可用 $PKSA_ANDROID_COMPAT_DISABLE = true 关闭。
# 3) 全部 patch 都包在 begin/rescue 里；任何一个失败只写日志，不影响启动。
# 4) 目录形态（非 zip）下 virtual? 恒为 false，行为与不打补丁完全一致。
#
# 回退
# ----
# 把本文件从 mkxp.json 的 preloadScript 数组里去掉即可；或在更早的 preload
# 里设 $PKSA_ANDROID_COMPAT_DISABLE = true。
#===============================================================================

if !defined?(PKSA_ANDROID_COMPAT_VERSION) && !(defined?($PKSA_ANDROID_COMPAT_DISABLE) && $PKSA_ANDROID_COMPAT_DISABLE)
  PKSA_ANDROID_COMPAT_VERSION = "1.0.0"

  module PksaAndroidCompat
    LOG_PATH  = "pksa_compat.log"
    MAX_CACHE = 20000
    ZIP_MTIME = Time.at(0)

    @exist_cache = {}
    @dir_cache   = {}
    @logged      = {}

    class << self
      attr_reader :exist_cache, :dir_cache

      def log(msg)
        begin
          key = msg.to_s
          return if @logged[key]
          @logged[key] = true
          line = "[" + Time.now.to_s + "] " + key
          if @real_open
            @real_open.call(LOG_PATH, "a") { |f| f.puts(line) }
          end
        rescue Exception
        end
      end

      # 保存真实 FS 的原方法（必须在覆盖之前调用）
      def save_originals
        @real_exist = if File.respond_to?(:pksa_real_exist?)
                        File.method(:pksa_real_exist?)
                      else
                        File.method(:exist?)
                      end
        @real_dir  = File.method(:directory?)
        @real_file = File.method(:file?)
        @real_open = File.method(:open)
      end

      def normalize(path)
        return "" if path.nil?
        path.to_s.tr("\\", "/")
      end

      def system_api?
        defined?(System) && System.respond_to?(:exists?)
      end

      def system_exists?(path)
        return false if !system_api?
        return false if path.nil?
        System.exists?(path) ? true : false
      rescue Exception
        false
      end

      def listdir(path)
        return nil if !system_api? || !System.respond_to?(:listdir)
        key = normalize(path)
        key = "." if key.empty?
        return @dir_cache[key] if @dir_cache.key?(key)
        r = System.listdir(key) rescue nil
        return nil if !r.is_a?(Array)
        @dir_cache[key] = r if @dir_cache.size < MAX_CACHE
        r
      rescue Exception
        nil
      end

      def real_exist?(path)
        return false if path.nil?
        m = @real_exist
        return false if m.nil?
        m.call(path) ? true : false
      rescue Exception
        false
      end

      def real_dir?(path)
        return false if path.nil?
        m = @real_dir
        return false if m.nil?
        m.call(path) ? true : false
      rescue Exception
        false
      end

      def real_file?(path)
        return false if path.nil?
        m = @real_file
        return false if m.nil?
        m.call(path) ? true : false
      rescue Exception
        false
      end

      # 真实 FS 没有、但 PhysFS（zip）里有 —— 这才需要兼容层。
      def virtual?(path)
        return false if path.nil?
        return false if real_exist?(path)
        system_exists?(path)
      end

      # zip 内容运行期不变；pbResolveBitmap 会重复探测同一批路径。
      def cached_virtual?(path)
        return false if path.nil?
        key = normalize(path)
        return @exist_cache[key] if @exist_cache.key?(key)
        r = system_exists?(key)
        @exist_cache[key] = r if @exist_cache.size < MAX_CACHE
        r
      rescue Exception
        false
      end

      # true/false/nil（nil = 无法判断目录还是文件）
      def entry_is_dir?(path)
        return true  if real_dir?(path)
        return false if real_file?(path)
        d = listdir(path)
        return true if d
        p = normalize(path).sub(%r{/+\z}, "")
        return false if p.empty?
        return false if !system_exists?(p)
        if File.extname(p).empty?
          return true if p =~ %r{\A(Graphics|Audio|Data|Fonts|Movies|PBS|Plugins)\z}
          return true if p =~ %r{/(Graphics|Audio|Data|Fonts|Movies|PBS|Plugins)/}
        end
        nil
      end

      def ensure_parent_dir(path)
        p = normalize(path)
        return if p.empty?
        dir = p.sub(%r{/[^/]*\z}, "")
        return if dir.empty? || dir == p
        mkdir_p(dir)
      end

      def mkdir_p(dir)
        return if dir.nil?
        d = normalize(dir).sub(%r{/+\z}, "")
        return if d.empty? || d == "." || d == "/"
        return if real_dir?(d)
        parent = d.sub(%r{/[^/]*\z}, "")
        mkdir_p(parent) if parent != d && !parent.empty?
        begin
          Dir.mkdir(d) if !real_dir?(d)
        rescue Errno::EEXIST
        rescue SystemCallError => e
          log("mkdir_p #{d}: #{e.class}: #{e.message}")
        end
      end

      def join_dir(base, path)
        p = normalize(path)
        return p if p.start_with?("/")
        b = normalize(base)
        return p if b.empty? || b == "."
        (b.sub(%r{/+\z}, "") + "/" + p).sub(%r{/\./}, "/")
      end

      def glob_pattern_dir(pattern)
        p = normalize(pattern)
        return nil if !p.include?("/")
        d = p.sub(%r{/[^/]*\z}, "")
        d.empty? ? nil : d
      end

      def glob_match(pattern, name)
        File.fnmatch(pattern, name, File::FNM_CASEFOLD | File::FNM_DOTMATCH)
      rescue Exception
        false
      end

      # 单层 glob（** 递归模式暂不支持）
      def glob_zip(pattern, virtual_cwd)
        p = normalize(pattern)
        return [] if p.empty?
        return [] if p.include?("**")
        if p.include?("/")
          dir_part = p.sub(%r{/[^/]*\z}, "")
          base     = p.sub(%r{\A.*/}, "")
        else
          dir_part = ""
          base     = p
        end
        target = dir_part.empty? ? (virtual_cwd || ".") : join_dir(virtual_cwd, dir_part)
        entries = listdir(target)
        return [] if entries.nil?
        prefix = (p.include?("/") ? p.sub(%r{[^/]*\z}, "") : "")
        out = []
        entries.each do |e|
          next if e.nil?
          out.push(prefix + e.to_s) if glob_match(base, e.to_s)
        end
        out
      rescue Exception
        []
      end

      def read_virtual(path, length = nil, offset = 0)
        return nil if !system_api? || !System.respond_to?(:open_read)
        io = System.open_read(path)
        return nil if io.nil?
        begin
          io.seek(offset.to_i) if offset && offset.to_i != 0
          length ? io.read(length.to_i) : io.read
        ensure
          begin
            io.close
          rescue Exception
          end
        end
      rescue Exception
        nil
      end

      def read_size(path)
        return nil if !system_api? || !System.respond_to?(:open_read)
        io = System.open_read(path)
        return nil if io.nil?
        begin
          io.size
        ensure
          begin
            io.close
          rescue Exception
          end
        end
      rescue Exception
        nil
      end

      def write_mode?(mode)
        return ((mode & 0x3) != 0) if mode.is_a?(Integer)
        m = mode.nil? ? "" : mode.to_s
        return false if m.empty?
        return false if m.start_with?("r") && !m.include?("+")
        true
      end
    end

    # ==========================================================================
    # patches（模块体顶层，不能用 def 包住 class/module）
    # ==========================================================================
    begin
      PksaAndroidCompat.save_originals
    rescue Exception => e
      PksaAndroidCompat.log("save_originals failed: #{e.class}: #{e.message}")
    end

    # ---- File.exist? / FileTest.exist? ----
    begin
      class << File
        unless method_defined?(:pksa_ac_exist)
          alias_method :pksa_ac_exist, :exist?
        end
        def exist?(path)
          return true if PksaAndroidCompat.real_exist?(path)
          PksaAndroidCompat.cached_virtual?(path)
        end
        def exists?(path)
          exist?(path)
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch File.exist? failed: #{e.class}: #{e.message}")
    end

    begin
      module ::FileTest
        class << self
          unless method_defined?(:pksa_ac_exist)
            alias_method :pksa_ac_exist, :exist?
          end
          def exist?(path)
            return true if PksaAndroidCompat.real_exist?(path)
            PksaAndroidCompat.cached_virtual?(path)
          end
          def exists?(path)
            exist?(path)
          end
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch FileTest.exist? failed: #{e.class}: #{e.message}")
    end

    # ---- File.file? / File.directory? ----
    begin
      class << File
        unless method_defined?(:pksa_ac_file_p)
          alias_method :pksa_ac_file_p, :file?
          alias_method :pksa_ac_dir_p,  :directory?
        end
        def file?(path)
          return true  if PksaAndroidCompat.real_file?(path)
          return false if PksaAndroidCompat.real_dir?(path)
          return false if PksaAndroidCompat.entry_is_dir?(path) == true
          PksaAndroidCompat.virtual?(path)
        end
        def directory?(path)
          return true  if PksaAndroidCompat.real_dir?(path)
          return false if PksaAndroidCompat.real_file?(path)
          PksaAndroidCompat.entry_is_dir?(path) == true
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch File.file?/directory? failed: #{e.class}: #{e.message}")
    end

    begin
      module ::FileTest
        class << self
          unless method_defined?(:pksa_ac_file_p)
            alias_method :pksa_ac_file_p, :file?
            alias_method :pksa_ac_dir_p,  :directory?
          end
          def file?(path)
            File.file?(path)
          end
          def directory?(path)
            File.directory?(path)
          end
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch FileTest.file?/directory? failed: #{e.class}: #{e.message}")
    end

    # ---- File.mtime ----
    begin
      class << File
        unless method_defined?(:pksa_ac_mtime)
          alias_method :pksa_ac_mtime, :mtime
        end
        def mtime(path)
          return pksa_ac_mtime(path) if PksaAndroidCompat.real_exist?(path)
          return PksaAndroidCompat::ZIP_MTIME if PksaAndroidCompat.virtual?(path)
          pksa_ac_mtime(path)
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch File.mtime failed: #{e.class}: #{e.message}")
    end

    # ---- File.size / FileTest.size ----
    begin
      class << File
        unless method_defined?(:pksa_ac_size)
          alias_method :pksa_ac_size, :size
        end
        def size(path)
          return pksa_ac_size(path) if PksaAndroidCompat.real_exist?(path)
          n = PksaAndroidCompat.read_size(path)
          n.nil? ? pksa_ac_size(path) : n
        end
      end
      module ::FileTest
        class << self
          def size(path)
            File.size(path)
          end
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch File.size failed: #{e.class}: #{e.message}")
    end

    # ---- File.read / binread / readlines ----
    begin
      class << File
        unless method_defined?(:pksa_ac_read)
          alias_method :pksa_ac_read,      :read
          alias_method :pksa_ac_binread,   :binread
          alias_method :pksa_ac_readlines, :readlines
        end
        def read(path, *args)
          begin
            return pksa_ac_read(path, *args)
          rescue Errno::ENOENT, Errno::EACCES => e
            data = PksaAndroidCompat.read_virtual(path, args[0], args[1] || 0)
            return data if !data.nil?
            raise e
          end
        end
        def binread(path, *args)
          begin
            return pksa_ac_binread(path, *args)
          rescue Errno::ENOENT, Errno::EACCES => e
            data = PksaAndroidCompat.read_virtual(path, args[0], args[1] || 0)
            return data if !data.nil?
            raise e
          end
        end
        def readlines(path, *args)
          begin
            return pksa_ac_readlines(path, *args)
          rescue Errno::ENOENT, Errno::EACCES => e
            data = PksaAndroidCompat.read_virtual(path)
            return data.lines.to_a if !data.nil?
            raise e
          end
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch File.read failed: #{e.class}: #{e.message}")
    end

    begin
      class << IO
        unless method_defined?(:pksa_ac_read)
          alias_method :pksa_ac_read, :read
        end
        def read(path, *args)
          begin
            return pksa_ac_read(path, *args)
          rescue Errno::ENOENT, Errno::EACCES => e
            data = PksaAndroidCompat.read_virtual(path, args[0], args[1] || 0)
            return data if !data.nil?
            raise e
          end
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch IO.read failed: #{e.class}: #{e.message}")
    end

    # ---- File.delete / File.rename ----
    begin
      class << File
        unless method_defined?(:pksa_ac_delete)
          alias_method :pksa_ac_delete, :delete
          alias_method :pksa_ac_rename, :rename
        end
        def delete(*paths)
          n = 0
          paths.each do |p|
            if !PksaAndroidCompat.real_exist?(p) && PksaAndroidCompat.system_exists?(p)
              PksaAndroidCompat.log("skip delete zip entry: #{p}")
              next
            end
            pksa_ac_delete(p)
            n += 1
          end
          n
        end
        def unlink(*paths)
          delete(*paths)
        end
        def rename(from, to)
          if !PksaAndroidCompat.real_exist?(from) && PksaAndroidCompat.system_exists?(from)
            PksaAndroidCompat.log("skip rename zip entry: #{from} -> #{to}")
            return 0
          end
          pksa_ac_rename(from, to)
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch File.delete failed: #{e.class}: #{e.message}")
    end

    # ---- Dir.exist? ----
    begin
      class << Dir
        unless method_defined?(:pksa_ac_exist_p)
          alias_method :pksa_ac_exist_p, :exist?
        end
        def exist?(path)
          return true if PksaAndroidCompat.real_dir?(path)
          PksaAndroidCompat.entry_is_dir?(path) == true
        end
        def exists?(path)
          exist?(path)
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch Dir.exist? failed: #{e.class}: #{e.message}")
    end

    # ---- File.open 写模式：父目录 ----
    begin
      class << File
        unless method_defined?(:pksa_ac_open)
          alias_method :pksa_ac_open, :open
        end
        def open(path, mode = "r", *rest, &blk)
          begin
            if PksaAndroidCompat.write_mode?(mode)
              PksaAndroidCompat.ensure_parent_dir(path)
            end
          rescue Exception
          end
          pksa_ac_open(path, mode, *rest, &blk)
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch File.open failed: #{e.class}: #{e.message}")
    end

    # ---- Dir.chdir（zip 目录用虚拟 cwd） ----
    begin
      class << Dir
        unless method_defined?(:pksa_ac_chdir)
          alias_method :pksa_ac_chdir, :chdir
        end
        def chdir(dir = nil, &blk)
          if dir.nil?
            return pksa_ac_chdir(&blk) if blk
            return pksa_ac_chdir
          end
          begin
            return pksa_ac_chdir(dir, &blk)
          rescue Errno::ENOENT, Errno::ENOTDIR
            raise if !PksaAndroidCompat.virtual?(dir)
            old = $PKSA_ZIP_CWD
            $PKSA_ZIP_CWD = PksaAndroidCompat.join_dir(old, dir)
            if blk
              begin
                return blk.call(dir)
              ensure
                $PKSA_ZIP_CWD = old
              end
            end
            return 0
          end
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch Dir.chdir failed: #{e.class}: #{e.message}")
    end

    # ---- Dir.glob / Dir[] ----
    begin
      class << Dir
        unless method_defined?(:pksa_ac_glob)
          alias_method :pksa_ac_glob, :glob
        end
        def glob(pattern, *args, &blk)
          args.pop if args.last.is_a?(Hash)
          patterns = pattern.is_a?(Array) ? pattern : [pattern]
          vcwd = (defined?($PKSA_ZIP_CWD) ? $PKSA_ZIP_CWD : nil)
          results = []
          patterns.each do |pat|
            if vcwd && !PksaAndroidCompat.real_dir?(vcwd)
              results.concat(PksaAndroidCompat.glob_zip(pat, vcwd))
            else
              got = nil
              begin
                got = pksa_ac_glob(pat, *args)
              rescue Errno::ENOENT
                got = []
              end
              if got.empty?
                dp = PksaAndroidCompat.glob_pattern_dir(pat)
                dp = PksaAndroidCompat.join_dir(vcwd, dp) if dp && vcwd
                if dp && !PksaAndroidCompat.real_dir?(dp) && PksaAndroidCompat.system_exists?(dp)
                  got = PksaAndroidCompat.glob_zip(pat, vcwd)
                end
              end
              results.concat(got)
            end
          end
          if blk
            results.each { |f| blk.call(f) }
            return nil
          end
          results
        end

        def [](*patterns)
          out = []
          patterns.each { |pat| out.concat(glob(pat)) }
          out
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch Dir.glob failed: #{e.class}: #{e.message}")
    end

    # ---- Dir.entries / foreach / children ----
    begin
      class << Dir
        unless method_defined?(:pksa_ac_entries)
          alias_method :pksa_ac_entries, :entries
          alias_method :pksa_ac_foreach, :foreach
          alias_method :pksa_ac_children, :children if method_defined?(:children)
        end
        def entries(path, *args)
          begin
            return pksa_ac_entries(path, *args)
          rescue Errno::ENOENT, Errno::ENOTDIR
            d = PksaAndroidCompat.listdir(path)
            return [] if d.nil? && !PksaAndroidCompat.system_exists?(path)
            [".", ".."] + (d || [])
          end
        end
        def children(path, *args)
          if respond_to?(:pksa_ac_children)
            begin
              return pksa_ac_children(path, *args)
            rescue Errno::ENOENT, Errno::ENOTDIR
            end
          end
          PksaAndroidCompat.listdir(path) || []
        end
        def foreach(path, *args, &blk)
          list = entries(path, *args)
          return list.each if !blk
          list.each { |e| blk.call(e) }
          nil
        end
      end
    rescue Exception => e
      PksaAndroidCompat.log("patch Dir.entries failed: #{e.class}: #{e.message}")
    end

    # ---- FileInt（System.open_read 返回类）补 mtime ----
    begin
      if defined?(FileInt)
        class ::FileInt
          def mtime
            PksaAndroidCompat::ZIP_MTIME
          end
        end
      end
    rescue Exception
    end

    begin
      PksaAndroidCompat.log("installed v#{PKSA_ANDROID_COMPAT_VERSION} listdir=" +
                            ((defined?(System) && System.respond_to?(:listdir)) ? "yes" : "no"))
    rescue Exception
    end
  end
end