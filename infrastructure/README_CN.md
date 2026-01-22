# 基础设施 - 视频预分析系统

本目录包含视频预分析系统所需的所有 AWS 资源的 Terraform 基础设施即代码 (IaC)。

## 架构概览

```
infrastructure/
├── terraform/
│   ├── main.tf                 # 根模块配置
│   ├── variables.tf            # 根变量
│   ├── outputs.tf              # 根输出
│   ├── terraform.tfvars.example
│   └── modules/
│       ├── dynamodb/           # DynamoDB 表
│       ├── s3/                 # S3 存储桶
│       ├── iam/                # IAM 角色和策略
│       ├── lambda/             # Lambda 函数
│       └── cloudwatch/         # 日志和监控
├── SCHEMA.md                   # DynamoDB 架构文档
├── SCHEMA_CN.md                # DynamoDB 架构（中文）
├── LAMBDA_IAM_POLICY.md        # IAM 策略文档
└── README.md                   # 本文件
```

## 快速开始

### 前置要求

- Terraform >= 1.0
- 已配置 AWS CLI 和适当的凭证
- 具有创建资源权限的 AWS 账户

### 部署

```bash
cd infrastructure/terraform

# 初始化 Terraform
terraform init

# 查看计划
terraform plan

# 应用配置
terraform apply
```

### 自定义配置

复制示例变量文件并根据需要修改：

```bash
cp terraform.tfvars.example terraform.tfvars
```

编辑 `terraform.tfvars`：

```hcl
aws_region   = "us-east-1"
environment  = "Production"
name_prefix  = "video-preanalysis"
```

## 模块

### DynamoDB 模块

创建所有 DynamoDB 表：

| 表名 | 描述 |
|------|------|
| Videos | 视频元数据和预分析状态 |
| Scenes | 场景索引及详细特征 |
| QueryTemplates | 用户定义的查询模板 |
| RenderJobs | 渲染任务信息 |
| Tenants | 租户信息和配置 |
| TenantUsage | 租户每日使用统计 |
| TaskQueue | 异步处理任务队列 |
| ApiKeys | API 密钥管理 |

### S3 模块

创建视频存储桶，包含：
- 启用版本控制
- 服务端加密
- 生命周期策略（转换到 IA/Glacier）
- 阻止公共访问

### IAM 模块

创建 Lambda 执行角色，包含以下策略：
- S3 访问
- DynamoDB 访问
- Bedrock 模型调用
- CloudWatch 指标
- SQS 访问
- 跨 Lambda 调用

### Lambda 模块

创建 Lambda 函数：
- 预分析处理器
- 上传处理器
- 查询处理器
- 渲染处理器
- 状态处理器

### CloudWatch 模块

创建监控资源：
- 所有 Lambda 函数的日志组
- CloudWatch 仪表板
- 错误和限流告警

## 输出

部署后，Terraform 输出包括：

```bash
# 查看所有输出
terraform output

# 获取特定输出
terraform output s3_bucket_name
terraform output dynamodb_table_names
terraform output lambda_function_arns
```

## 销毁

```bash
terraform destroy
```

**警告：** 这将删除所有资源，包括数据。如果 S3 存储桶包含对象，请在变量中设置 `s3_force_destroy = true`。

## 远程状态（生产环境推荐）

取消注释并配置 `main.tf` 中的后端：

```hcl
backend "s3" {
  bucket         = "your-terraform-state-bucket"
  key            = "video-preanalysis/terraform.tfstate"
  region         = "us-east-1"
  encrypt        = true
  dynamodb_table = "terraform-state-lock"
}
```

## 文档

- [DynamoDB 架构](./SCHEMA_CN.md) - 表结构和访问模式
- [IAM 策略](./LAMBDA_IAM_POLICY.md) - 完整的 IAM 角色和策略参考
