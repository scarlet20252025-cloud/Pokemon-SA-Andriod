# -*- coding: utf-8 -*-
#===============================================================================
# android_zlib.rb —— 安卓端补上 `require 'zlib'`
#
# 背景
# ----
# mkxp-z 的 PC 版在 binding-mri.cpp:296 有这么一句（会【自动】加载 Ruby 的 Zlib）：
#     rb_eval_string_protect("require('zlib') if !Kernel.const_defined?(:Zlib)", &state);
# 而**安卓树没有这段** → Elles 的 PluginManager 用到 Zlib 时报：
#     NameError: uninitialized constant PluginManager::Zlib
#     （PluginManager:650 in `runPlugins`）
#
# 这个脚本挂到 preloadScript 里补上，并把结果写进 _zlib.txt：
#     OK: Module            → Ruby 带了 zlib 扩展，问题解决
#     FAILED: LoadError ... → Ruby 编译时没带 zlib 扩展，得改用引擎侧修
#===============================================================================

begin
  __zr = nil
  begin
    require 'zlib'
    __zr = defined?(Zlib) ? "OK: #{Zlib.class}" : "require 成功，但 Zlib 仍未定义"
  rescue Exception => e
    __zr = "FAILED: #{e.class}: #{e.message}"
  end

  ['/storage/emulated/0/mkxp-z/_zlib.txt',
   File.join(Dir.pwd, '_zlib.txt'),
   '_zlib.txt'].each do |__p|
    begin
      File.open(__p, 'a') { |f| f.puts("#{Time.now}  #{__zr}  ruby=#{RUBY_VERSION}") }
      break
    rescue Exception
    end
  end
rescue Exception
end
