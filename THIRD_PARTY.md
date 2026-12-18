# 第三方代码与资源

[wg-toolkit-rs](https://github.com/theorzr/wg-toolkit-rs/tree/ff99e6ec2e15898623d69c2e5f7b73a6b84b7950) 的库部分位于 [server/vendor/wg-toolkit-rs](server/vendor/wg-toolkit-rs/)，版权归 Théo Rozier 等相应权利人所有，适用随附的 [MIT 许可](server/vendor/wg-toolkit-rs/LICENSE)。项目只保留库和构建元数据，缩减了 Cargo 工作区成员，并保留离线端对以下源码的本地改动。

- `wg-toolkit/src/app/base/mod.rs`
- `wg-toolkit/src/app/login/mod.rs`
- `wg-toolkit/src/net/filter/rsa.rs`
- `wg-toolkit/src/net/socket.rs`

其余 Rust 依赖见 [Cargo.lock](server/Cargo.lock)。各依赖沿用自己的许可。发布编译产物前请核对所用库和运行时的授权及随附声明。

本项目是玩家维护的非官方离线端，与游戏发行方无隶属或背书关系。游戏名称仅用于标识兼容版本。游戏、商标及素材归各自权利人所有。仓库不提供游戏客户端、导出的游戏数据、第三方运行时或其使用许可。
