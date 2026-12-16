# Nacos 2.4.3 的 AK/SK 插件装配

这套构建将 [nacos-aksk-auth-plugin](https://github.com/yangclove/nacos-aksk-auth-plugin) 的独立 JAR 放进 Nacos 2.4.3 镜像。Server 负责装配和启动检查，账号、授权、密钥和数据库迁移由各自的部署任务及插件负责。本目录没有初始化账号的 Java 命令。

## 两种构建

| Maven 参数 | Server 入口 | 提供名为 `nacos` 的鉴权服务 |
| --- | --- | --- |
| `-Prelease-nacos` | `com.alibaba.nacos.Nacos` | 原生 `NacosAuthPluginService` |
| `-Prelease-nacos,aksk` | `com.alibaba.nacos.AkskNacos` | 外部 `NacosAuthWithAkskPlugin` |

鉴权管理器按服务名查找实现，同名注册会相互覆盖。`aksk` 构建在编译期间仅替换默认鉴权模块的服务注册文件，保留 LDAP 注册和全部原生类，供插件继续调用原生登录与权限检查。切换构建方式要执行 `clean`，避免复用上次的文件。不要对生成的 Server JAR 再执行旧版重打包脚本。

## 在工作机准备文件

需要 JDK 17、Maven 3.9、Python 3.8 以上及 `sha256sum`。从 Nacos 仓库根目录执行，参数指向已经编译并经过审核的插件 JAR。插件与 Server 都要兼容 Java 8。示例路径需换成实际文件路径。

```sh
docker/aksk/build-server.sh /path/to/nacos-aksk-auth-plugin.jar
```

脚本在 `console/target/aksk-image/` 生成 Dockerfile、两个 JAR 和校验文件。它仅构建 Server 和验证装配，完整业务测试另行执行。依赖已经缓存时，可把 `-o` 作为第二个参数传给 Maven。不要把密码或运行期配置放入这个目录。

如只需要执行某个步骤，可以分别运行以下命令。

```sh
mvn -B -ntp -pl console -am -Prelease-nacos,aksk -Dmaven.test.skip=true clean package
python3 docker/aksk/verify.py console/target/nacos-server.jar /path/to/nacos-aksk-auth-plugin.jar
```

`verify.py` 检查 JAR 清单、原生注册项、Java 8 字节码及 Buffer.flip 的方法签名。它通过临时目录逐个测试正常插件、缺失插件、重复插件、同名服务冲突，以及分别缺失认证、gRPC、Spring 注册的情况。测试不启动 Nacos 服务，不需要数据库。普通发行包的回归验证需要单独构建，执行后会覆盖上面的输出目录。

```sh
mvn -B -ntp -pl console -am -Prelease-nacos -Dmaven.test.skip=true clean package
python3 docker/aksk/verify.py --plain console/target/nacos-server.jar
```

普通发行包沿用上游 Java 8 构建设置。若在较新 JDK 上构建普通包，请同时指定 `-Dmaven-compiler-plugin.version=3.13.0 -Dmaven.compiler.release=8`，确保不引用更高版本的 JDK 方法。

## 在镜像构建机执行

仅传输上一步生成的 `aksk-image/`，在目标目录验证文件并构建。默认基础镜像为 `nacos/nacos-server:v2.4.3`，可通过 `NACOS_BASE_IMAGE` 构建参数指定已核验的同版本镜像及摘要。

```sh
sha256sum -c SHA256SUMS
docker build --platform linux/amd64 -t nacos-server:2.4.3-aksk .
```

原镜像的启动脚本通过 `-Dloader.path` 加载 `/home/nacos/plugins/` 下的插件。镜像内的 `/home/nacos/target/nacos-server.jar` 使用 Spring Boot PropertiesLauncher。保持原入口，避免覆盖该目录或用 `loader.main` 跳过检查。

镜像通过 `NACOS_AUTH_CACHE_ENABLE=false` 关闭 2.4.3 原生用户与角色缓存，避免授权变更等待缓存刷新。若覆盖了原镜像的 `conf/application.properties`，请确认 `nacos.core.auth.caching.enabled=false`，也可在原有 `JAVA_OPT_EXT` 中追加 `--nacos.core.auth.caching.enabled=false`。独立运行 JAR 时在 `-jar` 之前增加 `-Dnacos.core.auth.caching.enabled=false`。

可以在镜像内单独验证注册情况。

```sh
docker run --rm --entrypoint java nacos-server:2.4.3-aksk \
  -Dloader.path=/home/nacos/plugins \
  -jar /home/nacos/target/nacos-server.jar --check-aksk-plugin
```

正常启动时，入口在打开监听端口前检查 `nacos` 的唯一实现、SDK 拦截器及 Spring 自动配置声明。检查失败会退出。检查成功后才进入原生 Nacos 启动流程。部署时仍需开启 Nacos 原生鉴权、使用 `nacos` 鉴权类型、配置插件和初始化数据库。仅通过装配检查无法证明实际鉴权、配置监听和撤销均正常，部署验收需覆盖原生登录、正确和错误的 AK/SK、越权拒绝及多节点撤销。

回退应整体恢复先前已验证的镜像及匹配的配置。单独删除插件会触发启动检查失败。
