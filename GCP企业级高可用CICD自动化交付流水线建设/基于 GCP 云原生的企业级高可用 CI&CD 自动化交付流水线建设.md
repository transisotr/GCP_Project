**项目名称**：基于 GCP 云原生的企业级高可用 CI/CD 自动化交付流水线建设
**项目架构**：GitHub + Cloud Build + Artifact Registry + Cloud Deploy + GKE (Regional) + Cloud Storage + GCE的块存储
**项目描述**：通过触发器检测 GitHub 上的项目是否有新的发布，如果有触发自动构建+部署自动化，通过GCE的永久性磁盘保存数据库数据。
![[Pasted image 20260624162344.png]]
- **本地调试与“双触发”路径：** Cloud Code 是 Google 提供的 IDE 插件（支持 VS Code / IntelliJ）。在实际企业开发中，开发者在写完代码后，往往不想**每次为了测试都提交一个 Git Commit**。他们会使用 Cloud Code 的 `Skaffold Run/Dev` 功能，直接在本地把代码打包并临时部署到 GKE 测试环境。
- **架构图的包含关系：** 架构图为了展现“全生命周期”的云原生开发体验，把“本地开发调试（Cloud Code）”和“线上自动化流水线（GitHub Trigger）”画在了同一个闭环里。

# 项目使用的资源
**GitHub**：
账号：robe_velocity@163.com
仓库：quizist

**GCP**：
项目：train-max-20260104

**Python 项目**：quizist

# 项目实施
## 1、配置 GitHub
1. 下载安装完 Git 后，配置 Github 邮箱和用户名
```sh
git config  user.email "robe_velocity@163.com"
git config  user.name "transisotr"
```
2. 检查你的本地 SSH Key 是否已经配置到 GitHub
	1. 如果提示：`git@github.com: Permission denied (publickey).`说明你还需要把公钥上传到 GitHub。(如果没通，最简单的做法是用记事本打开 `C:\Users\你的用户名\.ssh\id_rsa.pub`，复制全部内容，贴到 GitHub 后台的 SSH Keys 里面即可。)
	2. **如果提示**：`Hi [你的用户名]! You've successfully authenticated...` 说明 SSH 已通，直接看第三步。
```sh
ssh -T git@github.com
```
3. 打开终端，切换到你本地 Python 项目的根目录下，初始化本地 Git 仓库：
```sh
cd /path/to/your/quizist
git init
```
4. 在项目根目录下创建一个名为 `.gitignore` 的文件：
```sh
touch .gitignore
```
5. 用编辑器打开它，写入以下 Python 常见的忽略规则：
```sh
# 虚拟环境
venv/
.venv/
env/

# Python 字节码缓存
__pycache__/
*.pyc
*.pyo
*.pyd

# IDE / 编辑器配置
.vscode/
.idea/

# 环境变量与敏感信息
.env

# 数据库文件（如果本地测试用了 sqlite 等）
*.db
*.sqlite3
```
6. 将所有文件（除了 `.gitignore` 中忽略的）添加到暂存区：
```
git add .
```
7. 提交到本地仓库，并添加提交信息（如果是初次提交，习惯用 `feat: initial commit` 或 `init`）：
```
git commit -m "init: quizist base project"
```
7. 将本地主分支重命名为 `main`。GitHub 现在的默认主分支名叫 `main`，而你本地终端显示的是 `(master)`。为了保持一致，运行以下命令重命名：
```sh
git branch -M main
```
5. 去 GitHub 上打开你创建的 `quizist` 仓库页面，切换到 **SSH** 标签页，复制那个以 `git@github.com:` 开头的地址。然后在终端运行（注意替换为你实际复制的地址）：
```sh
git remote add origin git@github.com:transisotr/quizist.git
```
6. 万事俱备，运行这行命令把本地的 `main` 分支推送到远程的 `origin`（即 GitHub）：
```
git push -u origin main
```

### 问题记录与解决方案
#### 1、报错权限问题，问题出在**VPN（代理软件）和系统的 SSH 流量发生了冲突**。
```
Connection reset by 20.205.243.166 port 22
fatal: Could not read from remote repository.
Please make sure you have the correct access rights
and the repository exists.
```
解决方案：
1. 在 Git Bash 中直接运行以下命令，打开（或创建）你的 SSH 配置文件：
```
nano ~/.ssh/config
```
2. 在里面粘贴下面这段配置，保存退出：
```
Host github.com
	Hostname ssh.github.com
	Port 443
	User git
```
#### 2、报错权限问题，问题出在**SSH 密钥放错了地方**。
```
> **`ERROR: The key you are authenticating with has been marked as read only.`**
```
1. 点击右上角你的**头像**，选择 **Settings**（设置）。
2. 在左侧菜单栏找到并点击 **SSH and GPG keys**。
3. 点击右上角的 **New SSH Key** 按钮，添加SSH Key。
4. 清理之前的“只读仓库密钥”（重要）：
	1. 进入你的 `quizist` 仓库页面。
	2. 点击仓库顶部的 **Settings** 选项卡。
	3. 在左侧菜单找到 **Deploy keys**。
	4. 如果看到了你的密钥，点击 **Delete** 将其删除。
## 2、GCP 环境配置
```sh
# 设置项目 ID 与地域
export PROJECT_ID=$(gcloud config get-value project)
# 如果不选择具体的地点的话，则为多区域，满足容灾与高可用的要求
# 多区域存储库的操作速度可能比单区域存储库慢。此外，如果多区域存储库发生运行故障，则该存储库的所有用户（无论位于哪个区域）都将受到影响。
export REGION="us"
export CLUSTER_NAME="test-env-cluster"
export REPO_NAME="app-repo"

# 1. 激活谷歌云相关 API
gcloud services enable \
    container.googleapis.com \
    artifactregistry.googleapis.com \
    cloudbuild.googleapis.com \
    clouddeploy.googleapis.com
```
### 步骤 1：创建具有容灾能力的 Artifact Registry
```sh
# 创建多区域高可用的 Docker 镜像仓库
gcloud artifacts repositories create app-repo \
    --repository-format=docker \
    --location=us \
    --description="Production-ready High Availability Docker Repository" \
    --immutable-tags \
    --async \
    --disable-vulnerability-scanning
```
> 这种创建方式没有启用漏扫，也不推荐启用漏洞扫描
> 您的镜像仓库未受到已知漏洞的监控。Google Cloud 提供过去 30 天内所有推送或拉取镜像的自动漏洞监控服务，费用为每张镜像 0.26 美元。
> (https://cloud.google.com/container-analysis/docs/container-scanning-overview)

### 步骤 2：创建可用区级高可用的 GKE 测试环境集群
普通的单可用区（Zonal）集群不符合容灾要求。我们创建一个 **Autopilot** 集群，它的控制平面（Master）由 Google 自动实现跨可用区的区域级高可用。工作节点则会根据业务负载的 Pod 调度需求，在 `us-central1` 的多个可用区中动态按需创建和弹性伸缩。
```sh
# 创建区域级 GKE 集群（自动跨 3 个可用区防灾）
# 如果想要创建跨区域的高可用容灾集群，在 GCP 上，标准的“多区域高可用容灾”架构是“多集群 + Fleet”。也就是创建两个一样的集群部署在不同的区域，都注册在Fleet中。
gcloud beta container --project "train-max-20260104" \
  clusters create-auto "autopilot-cluster-1" \
  --region "us-central1" \
  --release-channel "regular" \
  --network "projects/train-max-20260104/global/networks/training-max-test-vpc" \
  --subnetwork "projects/train-max-20260104/regions/us-central1/subnetworks/training-max-test-vpc-sub" \
  --cluster-ipv4-cidr="/17" \
  --binauthz-evaluation-mode=DISABLED \
  --fleet-project=train-max-20260104
```

- 在本地访问 `k8s` 的方式：[安装`kubectl`和配置集群访问](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-access-for-kubectl)

### 步骤 3：编写流水线配置文件
在项目的根目录创建以下五个资源文件。
1. cloudbuild.yaml
2. clouddeploy.yaml
3. skaffold.yaml
4. deployment.yaml
5. `.gcloudignore`

#### ① 编写 `cloudbuild.yaml` (CI 阶段)
这个文件定义了 Cloud Build 如何拉取代码、构建 Docker 镜像、打上 Git Commit SHA 标签、推送到 Artifact Registry，最后触发 Cloud Deploy 发起部署。
```yaml
# ==========================================================================
# cloudbuild.yaml — CI 阶段（持续集成）
# ==========================================================================
# 【这个文件的作用？】
#   当你 git push 到 GitHub 时，Cloud Build 会自动触发，按以下步骤执行：
#   1. 拉取代码
#   2. 用 Dockerfile 构建 Docker 镜像
#   3. 给镜像打上 Git Commit SHA 标签（方便版本回溯）
#   4. 推送到 Artifact Registry（GCP 的私有镜像仓库）
#   5. 触发 Cloud Deploy 开始 CD 阶段
# 【环境配置】
#   Project ID:  train-max-20260104
#   Registry:    us-docker.pkg.dev/train-max-20260104/app-repo  (多区域 us)
#   GKE 集群:    autopilot-cluster-1 @ us-central1
#   Cloud Deploy 区域: us-central1
# ==========================================================================
steps:
  # ------------------------------------------------------------------------
  # 步骤 1：构建 Docker 镜像
  # ------------------------------------------------------------------------
  # 镜像地址格式：<区域>-docker.pkg.dev/<项目ID>/<仓库名>/<镜像名>:<标签>
  # 这里用 $SHORT_SHA（Git Commit 前 7 位）作为标签，每次提交唯一
  - name: 'gcr.io/cloud-builders/docker'
    args:
      - 'build'
      - '-t'
      - 'us-docker.pkg.dev/$PROJECT_ID/app-repo/quizist:$SHORT_SHA'
      - '.'
  # ------------------------------------------------------------------------
  # 步骤 2：推送镜像到 Artifact Registry
  # -----------------------------------------------------------------------
  # Artifact Registry 仓库创建在多区域 "us"，自带跨区域容灾
  - name: 'gcr.io/cloud-builders/docker'
    args:
      - 'push'
      - 'us-docker.pkg.dev/$PROJECT_ID/app-repo/quizist:$SHORT_SHA'
  # ------------------------------------------------------------------------
  # 步骤 3：触发 Cloud Deploy 交付流水线
  # ------------------------------------------------------------------------
  # 创建一个 Release，Cloud Deploy 会按 clouddeploy.yaml 的定义部署到 GKE
  # --region 必须是具体区域（us-central1），不能用多区域 "us"
  # --images 格式：<deployment.yaml 中 container 的 name>=<镜像地址>
  - name: 'gcr.io/google.com/cloudsdktool/cloud-sdk'
    entrypoint: 'gcloud'
    args:
      - 'deploy'
      - 'releases'
      - 'create'
      - 'release-$SHORT_SHA'
      - '--delivery-pipeline=ha-delivery-pipeline'
      - '--region=us-central1'
      - '--images=quizist-image=us-docker.pkg.dev/$PROJECT_ID/app-repo/quizist:$SHORT_SHA'
# 构建选项
options:
  logging: CLOUD_LOGGING_ONLY
```
#### ② 编写 `clouddeploy.yaml` (CD 阶段)

定义交付管道和目标环境（Target）。
```yaml
# ==========================================================================
# clouddeploy.yaml — CD 阶段（持续部署/交付）
# ==========================================================================
# 【环境配置】
#   Project ID:  train-max-20260104
#   GKE 集群:    autopilot-cluster-1 @ us-central1 (Regional, Autopilot)
#   Cloud Deploy 区域: us-central1
# 【如何应用这个文件？】
#   gcloud deploy apply --file=clouddeploy.yaml --region=us-central1
# ==========================================================================
# --------- 交付管道定义 ---------
apiVersion: deploy.cloud.google.com/v1
kind: DeliveryPipeline
metadata:
  name: ha-delivery-pipeline          # 管道名称，cloudbuild.yaml 里要引用
description: "High Availability CI/CD Delivery Pipeline"
serialPipeline:
  stages:
    - targetId: test-environment      # 第一站：测试环境
---
# --------- 目标环境：测试 GKE 集群 ---------
apiVersion: deploy.cloud.google.com/v1
kind: Target
metadata:
  name: test-environment
description: "GKE Regional Autopilot Cluster"
gke:
  # 集群完整路径：projects/<项目ID>/locations/<区域>/clusters/<集群名>
  cluster: projects/train-max-20260104/locations/us-central1/clusters/autopilot-cluster-1
```
_(注意：请将上面文件中的 `YOUR_PROJECT_ID_HERE` 替换为你的实际 GCP Project ID)_
#### ③ 编写 Kubernetes 部署清单 `skaffold.yaml` 与 `deployment.yaml`

Cloud Deploy 默认依赖 Skaffold 来管理 Kubernetes 资源清单。

`skaffold.yaml`:
```yaml
# ===========================================================================
# skaffold.yaml — Skaffold 配置
# ==========================================================================
# 【什么是 Skaffold？】
#   Google 开源的 Kubernetes 开发/部署工具。
#   Cloud Deploy 底层依赖 Skaffold 来管理"要部署哪些 K8s 资源清单"。
# 【这个文件的作用？】
#   告诉 Cloud Deploy / Skaffold：K8s 的 YAML 清单文件在哪里。
#   Cloud Deploy 部署时会读取这里指定的 deployment.yaml，把镜像注入后应用到 GKE。
# ==========================================================================
apiVersion: skaffold/v4beta7
kind: Config
# manifests：声明 K8s 资源清单文件
manifests:
  rawYaml:
    - deployment.yaml        # 指向同目录下的 deployment.yaml
```

`deployment.yaml` (标准的 K8s 部署清单，镜像占位符由 Cloud Deploy 动态注入)：
```yaml
# ==========================================================================
# deployment.yaml — Kubernetes 部署清单
# ==========================================================================
#
# 【环境配置】
#   GKE Autopilot 集群: autopilot-cluster-1 @ us-central1
#
# 【重要：SQLite + 多副本的限制】
#   SQLite 是单文件数据库，不支持多个进程/Pod 同时写入。
#   如果用 3 个副本，每个 Pod 有独立的 quizist.db → 数据不一致
#   （用户在 Pod A 注册，Pod B 查不到该用户）。
#   当前测试环境使用 1 副本 + PersistentVolume（数据持久化）。
#   生产环境建议改用 PostgreSQL + 多副本。
# ==========================================================================
# --------- 资源 1：PersistentVolumeClaim（持久化存储） ---------
# 【为什么要这个？】
#   没有 PVC 的话，Pod 重启后 quizist.db 丢失，所有用户数据清零。
#   PVC 会挂载一块持久磁盘，即使 Pod 被删除/重建，数据依然保留。
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: quizist-data-pvc
spec:
  accessModes:
    - ReadWriteOnce          # 只能被一个 Pod 挂载（SQLite 要求）
  resources:
    requests:
      storage: 1Gi           # 1GB 足够 SQLite 使用
---
# --------- 资源 2：Deployment ---------
apiVersion: apps/v1
kind: Deployment
metadata:
  name: quizist-app
spec:
  replicas: 1                        # ★ SQLite 限制：只能 1 副本
                                     # 生产环境换 PostgreSQL 后可改为 3
  selector:
    matchLabels:
      app: quizist-app
  template:
    metadata:
      labels:
        app: quizist-app
    spec:
      securityContext:        # 为整个 Pod 级别加上 fsGroup
        runAsNonRoot: true
        runAsUser: 1000
        fsGroup: 1000          # 加上这行！让 K8s 自动把挂载卷的权限批给 UID 1000 所在的组
      containers:
        - name: quizist-image        # ★ 必须和 cloudbuild.yaml 中 --images 的 key 一致
          image: quizist-image       # Cloud Deploy 部署时会替换为真实地址
          ports:
            - containerPort: 8000
          env:
            - name: DATA_DIR
              value: "/app/data"     # 数据库和密钥文件的存储目录（挂载持久卷）
          resources:
            requests:
              cpu: "250m"
              memory: "512Mi"
            limits:
              cpu: "1000m"
              memory: "1Gi"
          securityContext:
            runAsNonRoot: true
            runAsUser: 1000          # 和 Dockerfile 中的 appuser UID 一致
            allowPrivilegeEscalation: false
          # ★ 挂载持久卷到 /app/data（不覆盖应用代码）
          # quizist.db 和 .fernet_key 都在 /app/data/ 下，数据持久化
          volumeMounts:
            - name: data-volume
              mountPath: /app/data
          # 健康检查
          livenessProbe:
            httpGet:
              path: /api/health
              port: 8000
            initialDelaySeconds: 15
            periodSeconds: 30
          readinessProbe:
            httpGet:
              path: /api/health
              port: 8000
            initialDelaySeconds: 5
            periodSeconds: 10
      volumes:
        - name: data-volume
          persistentVolumeClaim:
            claimName: quizist-data-pvc
---
# --------- 资源 3：Service ---------
apiVersion: v1
kind: Service
metadata:
  name: quizist-service
spec:
  type: LoadBalancer                 # GKE 自动创建 Cloud Load Balancer
  ports:
    - port: 80
      targetPort: 8000
  selector:
    app: quizist-app
```
#### ④ 编写 .gcloudignore
`.gcloudignore` 用于在上传构建上下文时忽略掉依赖环境。`gcloud builds submit` 上传构建上下文时，**只认 `.gcloudignore`，不认 `.dockerignore`**。
```
# ==========================================================================
# .gcloudignore — Cloud Build 上传时忽略的文件
# ==========================================================================
#
# 【为什么需要这个文件？】
#   gcloud builds submit 会把当前目录所有文件上传到 Cloud Build 作为构建上下文。
#   如果没有 .gcloudignore，mingw64/、node_modules/ 等几个 G 的垃圾也会被上传。
#
#   .dockerignore 只影响 docker build 命令，不影响 gcloud 的上传！
#   两个文件都需要。
# ==========================================================================
# GCP 自动生成的默认忽略项
.gcloudignore
.git
.gitignore

# Python 缓存和虚拟环境
**/__pycache__
**/*.pyc
**/venv
**/.venv
  
# Node 依赖和构建产物（Docker 构建时会重新安装）
**/node_modules
frontend/dist

# 数据库文件
# **/*.db

# MinGW 工具链（Tauri 桌面端构建用，云端只部署 Web 版，完全不需要）
mingw64

# Tauri 桌面端（云端只部署 Web 版）
frontend/src-tauri

# 脚本和废弃方案
scripts
Archive
openspec

# IDE 配置
.vscode
.idea

# 密钥文件
*.fernet_key

# 文档
*.md

# 临时文件
*.log
*.tmp
```
### 步骤 4：测试 Cloud Deploy 是否有效
#### ① 注册 CD 管道（让 GCP 知道你有这个流水线）
```sh
gcloud deploy apply --file=clouddeploy.yaml --region=us-central1
```
#### ② 直接本地提交构建（模拟 Git Push 的效果）
运行以下命令，Cloud Build 会把当前目录下的所有文件打包上传到谷歌云，并严格按照 `cloudbuild.yaml` 的指示开始构建镜像、推送到 Artifact Registry，并通知 Cloud Deploy 部署到 GKE：
```sh
gcloud builds submit --config=cloudbuild.yaml --substitutions=SHORT_SHA=testv1
```
运行后，你可以在 GCP 控制台的 **Cloud Build** 和 **Cloud Deploy** 界面，实时看到进度条和部署动态。
### 步骤 5：建立代码库联动（自动化触发器）
#### ① 在控制台连接 GitHub 仓库

[连接到 GitHub 的 CLI 和 terraform 方式](https://docs.cloud.google.com/build/docs/automating-builds/github/connect-repo-github?generation=2nd-gen#connect_to_a_github_host)

由于 Google Cloud 需要获得你 GitHub 仓库的 Webhook 通知权限，这一步需要你在浏览器里点几下：
1. 登录 [Google Cloud Console](https://console.cloud.google.com/)。
2. 在左侧导航栏或者顶部搜索框进入 **Cloud Build -> Repositories (部分界面显示为“确认连接”)**。
3. 点击 **Link Repository (连接存储库)**。
4. 选择 **GitHub (Cloud Build GitHub App)** — 这是谷歌官方推荐的安全连接方式。
5. 按照屏幕提示，授权并选择你当前的 `quizist` 仓库，点击 **Connect**。
#### ② 用命令行快速创建 Trigger（触发器）
[## 创建 GitHub触发器](https://docs.cloud.google.com/build/docs/automating-builds/github/build-repos-from-github?generation=2nd-gen#create_a_github_trigger)
仓库连接成功后，我们直接使用强大的 `gcloud` 命令行在本地为它装上“大门传感器”。
请在你的终端中运行以下命令：
```sh
# 查看项目名
gcloud builds repositories list --connection="training-max-test-ci" --region=us-central1

# 创建触发器
gcloud builds triggers create github \
  --name=quizist-main-trigger \
  --repository=projects/train-max-20260104/locations/us-central1/connections/training-max-test-ci/repositories/transisotr-quizist \
  --branch-pattern=^main$ \
  --build-config=cloudbuild.yaml \
  --region=us-central1 \
  --service-account=projects/train-max-20260104/serviceAccounts/443921988188-compute@developer.gserviceaccount.com
```

# 项目搭建过程中会用到的指令

```
# 列出镜像仓库有哪些
gcloud artifacts repositories list
```

**删除存储库**
```sh
# 实践
gcloud artifacts repositories delete $REPO_NAME --location=$REGION --async

# 命令选项
gcloud artifacts repositories delete REPOSITORY \
[--location=LOCATION] [--async]
```
- REPOSITORY是仓库的名称。
- `LOCATION`是存储库的区域或多区域 [位置](https://docs.cloud.google.com/artifact-registry/docs/repo-locations)。如果设置了[默认值](https://docs.cloud.google.com/artifact-registry/docs/repositories/gcloud-defaults#set)，则可以省略此标志。
- `--async`立即返回，无需等待正在进行的操作完成。

**删除集群**
```sh
gcloud container clusters delete autopilot-cluster-1 --region=us-central1
```

```sh
# 查看 KMS 中密钥信息
gcloud kms keys describe cicd \
    --keyring=traning-max-cicd \
    --location=us-central1 \
    --project=train-max-20260104
```

# 项目中使用到的三个存储桶
觉上，Cloud Build 需要一个桶，Cloud Deploy 需要一个桶，似乎两个就够了。但实际上，GCP 在底层为你自动或手动创建了三个，它们的具体分工如下：

### 桶 1：Cloud Build 源码与日志桶（格式通常为 `<project_id>_cloudbuild` 或 `*.cloudbuild-logs.googleusercontent.com`）

- **为什么需要：** 当 GitHub 触发 Cloud Build 时，Cloud Build 的构建器（Worker 机）并不是直接对着 GitHub 仓库读代码的。它会先将触发分支的代码打包成一个 `source.tgz` 压缩包，**暂存到这个 GCS 桶中**，再由负责构建的容器拉下来执行 `docker build`。同时，你的构建日志也会实时存放在这里。
    

### 桶 2：Cloud Deploy 渲染产物桶（格式通常为 `us-central1.deploy-artifacts.*`）

- **为什么需要：** 在你的 `cloudbuild.yaml` 的最后一步，执行了 `gcloud deploy releases create`。此时，Cloud Deploy 会在后台调用 **Skaffold**，将你的 `deployment.yaml` 和 `skaffold.yaml` 融合成一个“完全渲染后”的 K8s 清单。这个**已经注入了最新镜像 Tag 的最终 YAML 文件**，必须有一个安全的地方存放，以便后续拉起部署，这个桶就是干这个的。
    

### 桶 3：Pipeline（流水线配置/缓存/Artifacts）存储桶

- **为什么需要：** 1. **缓存加速：** 如果你在 Cloud Build 中配置了缓存（比如前端 `node_modules` 或 Python 的 `pip` 缓存），为了让下一次构建更快，这些缓存需要独立存放在一个桶里。
    
    2. **多层传递：** 在某些复杂架构中，可能还会包含一组专门存放跨流水线共享配置（如凭据、特定环境环境变量、Skaffold 配置模板）的自定义存储桶。
    

### 📊 总结：数据在各个桶与制品库之间的流转逻辑

| **阶段**         | **动作**                  | **数据存放在哪？**                                            |
| -------------- | ----------------------- | ------------------------------------------------------ |
| **Trigger 触发** | GitHub 代码被打包拉取          | 存入 **Cloud Build 存储桶**                                 |
| **CI 构建中**     | 依赖包缓存、临时文件              | 存入 **Pipeline 缓存存储桶**（可选/加速用）                          |
| **CI 结束**      | Docker 镜像生成并推送          | 存入 **Artifact Registry（制品库）**                          |
| **CD 触发**      | 渲染生成最终的 K8s 部署清单 (YAML) | 存入 **Cloud Deploy 存储桶**                                |
| **CD 部署**      | GKE 提取最终 YAML 和 镜像进行部署  | 从 **Cloud Deploy 桶**读 YAML，从 **Artifact Registry** 拉镜像 |

