# -*- coding: utf-8 -*-
#===============================================================================
# pk_launch_compat.rb —— System.launch 失败时不要掀桌子
#
# 背景
# ----
# 引擎的 System.launch 原本是「拼一条系统命令，再 std::system() 执行」：
#   Windows 用 start /b，Linux/安卓用 xdg-open。
# 安卓里既没有 shell 也没有 xdg-open，所以这个调用【必定】失败，
# 引擎随即 raise MKXPError。
#
# 而 MKXPError 是直接挂在 Exception 下的（binding-util.cpp 里
#   rb_define_class("MKXPError", rb_eException)，**不是** StandardError），
# 插件又通常在界面循环里裸调 System.launch，异常一路冒到 mainFunction，
# 整个界面当场崩掉 —— 真实症状：标题界面点「访问作者主页」整屏报错退不回来。
#
# 这里做的事
# ----------
# 给 System.launch 套一层：成功照旧返回 true；失败只写一行日志、返回 false，不再抛。
# 引擎修好以后（安卓走 Java Intent，真能唤起浏览器）本层等于不存在。
#
# 注意
# ----
# 1) rescue 必须写 Exception。MKXPError 不继承 StandardError，写 StandardError 兜不住。
# 2) 本脚本是两端的（PC 的 mkxp.json 挂同一个 preloadScript 数组），
#    PC 上走成功路径，不受影响。
# 3) 只降级、不吞别的错：对象只包了 launch 这一层，界面逻辑本身照旧会报错。
#===============================================================================

begin
  if defined?(System) && System.respond_to?(:launch)
    module System
      class << self
        unless method_defined?(:pk_orig_launch) || private_method_defined?(:pk_orig_launch)
          alias_method :pk_orig_launch, :launch

          def launch(url, *rest)
            pk_orig_launch(url, *rest)
            true
          rescue Exception => e
            begin
              [File.join(Dir.pwd, '_launch.log'),
               '/storage/emulated/0/mkxp-z/_launch.log',
               '_launch.log'].each do |__p|
                begin
                  File.open(__p, 'a') { |__f| __f.puts("#{Time.now}  #{url}  #{e.class}: #{e.message}") }
                  break
                rescue Exception
                end
              end
            rescue Exception
            end
            false
          end
        end
      end
    end
  end
rescue Exception
end
