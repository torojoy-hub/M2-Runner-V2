# 编译 m2_attack_dll2.dll（已有 MSVC）

游戏注入需要 **32 位** DLL。你已有 MSVC 时，任选一种方式即可。

## 方式 A：双击（推荐）

1. 在 **RUNNER V2** 根目录双击 **`一键编译DLL.bat`**
2. 看到 `UPDATED: m2_attack_dll2.dll` 即成功（脚本：`m2_attack_dll/build_and_copy.bat`）
3. **完全退出游戏和 Runner**，重新打开游戏，再启动 Runner（重新注入）
4. 启动日志 **不得** 出现 `TEST_INVALID WARN already_injected`（出现则本次测试无效，见 `docs/MEMORY_DLL_CONTRACT.md` §0）

## 方式 B：VS 自带的 x86 命令行（最稳）

1. 开始菜单搜索：**`x86 Native Tools Command Prompt for VS`**（或 VS 2022 的 x86 本机工具）
2. 在黑色窗口里输入（路径按你的实际目录改）：

```bat
cd /d "C:\Users\pc\Desktop\GameBot_YOLO_Studio_V1_Full\GameBot_M2_YOLO_Runner_V1\RUNNER V2\m2_attack_dll"
build_and_copy.bat
```

3. 显示 `BUILD OK` 后，完全退出游戏和 Runner 再开

## 若提示 compile failed (exit 255) 或 C1017

常见原因已修复：源码里不能用 `#if sizeof(...)`。请拉取最新代码后再编译。

失败时查看：`m2_attack_dll\build_msvc_last.log`（一键脚本会自动打印最后几行）。

## 若提示找不到 cl.exe

打开 **Visual Studio Installer** → 你的 VS → **修改** → 勾选：

- 使用 C++ 的桌面开发（或「Desktop development with C++」）
- **MSVC v143**（或当前版本）生成工具
- **Windows 10/11 SDK**
- **MSVC v143 - VS 2022 C++ x86/x64 生成工具**（必须含 x86）

安装完成后重新运行 **方式 A** 或 **方式 B**。

## 成功标志

- 文件存在：`m2_attack_dll\m2_attack_dll2.dll`
- Runner 日志里注入路径指向该文件，且 `[V2_DLL] set_rate_limit ... ok`
