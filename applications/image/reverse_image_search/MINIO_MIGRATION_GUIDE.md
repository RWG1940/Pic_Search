# MinIO 迁移指南

## 概述

项目已成功集成 MinIO 对象存储，用于存储和管理百万级图片。原本存储在本地文件系统的图片现在将存储在 MinIO 中，提供更好的扩展性和可靠性。

## 主要变更

### 1. 新增依赖
- 添加了 `minio==7.1.17` 到 requirements.txt

### 2. 配置更新
在 `config.py` 中添加了 MinIO 配置：
```python
MINIO_HOST = "192.168.255.121"  # MinIO 服务器地址
MINIO_PORT = 9000               # MinIO 端口
MINIO_ACCESS_KEY = "minioadmin" # 访问密钥
MINIO_SECRET_KEY = "minioadmin" # 密钥
MINIO_BUCKET_NAME = "images"    # 存储桶名称
MINIO_SECURE = False            # 是否使用 HTTPS
```

### 3. 新增 MinIO 帮助类
创建了 `minio_helpers.py` 提供以下功能：
- `upload_image()`: 上传图片到 MinIO
- `download_image()`: 从 MinIO 下载图片
- `delete_image()`: 从 MinIO 删除图片
- `get_presigned_url()`: 获取图片访问链接
- `list_images()`: 列出指定表的所有图片

### 4. API 变更

#### 图片上传 `/pic-search/pic-upload`
- 图片现在存储在 MinIO 而不是本地文件系统
- 数据库中存储的是 MinIO 对象名，格式：`{table_name}/{unique_id}.{extension}`
- 上传过程：图片 → MinIO → 临时文件（特征提取）→ 删除临时文件

#### 图片获取 `/pic-search/get-img`
- 返回 MinIO 预签名 URL 重定向
- 不再直接返回本地文件

#### 图片删除 `/pic-search/pic-delete`
- 同时从数据库和 MinIO 中删除图片

## 环境变量配置

可通过环境变量自定义 MinIO 配置：

```bash
export MINIO_HOST="your-minio-host"
export MINIO_PORT="9000"
export MINIO_ACCESS_KEY="your-access-key"
export MINIO_SECRET_KEY="your-secret-key"
export MINIO_BUCKET_NAME="your-bucket-name"
export MINIO_SECURE="false"  # 或 "true" 启用 HTTPS
```

## 部署步骤

1. **安装新依赖**：
   ```bash
   pip install -r requirements.txt
   ```

2. **启动 MinIO 服务**：
   ```bash
   docker-compose up -d minio
   ```

3. **确保存储桶存在**：
   MinIO 帮助类会自动创建指定的存储桶

4. **重启应用服务**：
   ```bash
   docker-compose restart webserver
   ```

## 数据迁移

如果你有现有的本地图片数据需要迁移到 MinIO：

1. **备份现有数据**
2. **创建迁移脚本**（推荐）
3. **批量上传到 MinIO**
4. **更新数据库路径记录**

## 优势

### 可扩展性
- 支持分布式存储
- 轻松处理百万级图片
- 横向扩展能力

### 可靠性
- 数据冗余存储
- 自动故障恢复
- 数据一致性保证

### 性能
- 预签名 URL 减少服务器负载
- CDN 集成支持
- 并发访问优化

### 管理便利
- Web UI 管理界面
- S3 兼容 API
- 完善的监控和日志

## 注意事项

1. **临时文件清理**：上传过程中会创建临时文件用于特征提取，确保及时清理
2. **URL 有效期**：预签名 URL 有过期时间，默认为 1 小时
3. **网络配置**：确保应用服务器能访问 MinIO 服务
4. **存储容量**：根据预期图片数量规划 MinIO 存储容量

## 故障排除

### MinIO 连接失败
- 检查 MINIO_HOST 和 MINIO_PORT 配置
- 确认 MinIO 服务正在运行
- 检查网络连接和防火墙设置

### 存储桶创建失败
- 确认访问密钥有正确权限
- 检查存储桶名称是否符合命名规范

### 图片上传失败
- 检查存储空间是否充足
- 确认图片格式是否支持
- 查看应用日志获取详细错误信息