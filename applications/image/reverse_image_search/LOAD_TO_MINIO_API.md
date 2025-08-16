# 批量加载图片到 MinIO 接口说明

## 接口概述

新增了 `/pic-search/load-directory-minio` 接口，用于将服务器本地图片目录批量上传到 MinIO 对象存储，并同时创建向量索引和数据库记录。

## 接口详情

### 基本信息
- **接口路径**: `POST /pic-search/load-directory-minio`
- **功能**: 批量加载本地图片到 MinIO + 创建向量索引 + 数据库记录
- **处理方式**: 异步后台任务

### 请求参数
```json
{
    "table_name": "公司表名",
    "pic_location": "图片目录相对路径"
}
```

**参数说明**:
- `table_name`: 必填，用作 MySQL 表名和 Milvus 集合名
- `pic_location`: 必填，相对于 `/data` 目录的图片文件夹路径

### 响应格式
```json
{
    "status": true,
    "message": "图片加载到 MinIO 任务已开始处理",
    "data": null
}
```

## 使用示例

### 1. 调用接口
```bash
curl -X POST "http://localhost:5001/pic-search/load-directory-minio" \
     -H "Content-Type: application/json" \
     -d '{
         "table_name": "rwg_company",
         "pic_location": "rwg_company/images"
     }'
```

### 2. 检查进度
```bash
curl "http://localhost:5001/pic-search/load-directory-progress"
```

响应示例:
```json
{
    "status": true,
    "message": "成功获取加载进度",
    "data": {
        "current": 150,
        "total": 500
    }
}
```

## 工作流程

### 1. 图片处理流程
```
本地图片目录 → 读取图片 → 上传到 MinIO → 提取特征 → 插入 Milvus → 记录到 MySQL
```

### 2. 批量处理策略
- **批次大小**: 每批处理 100 张图片
- **进度跟踪**: 实时更新处理进度到缓存
- **错误处理**: 单张图片失败不影响其他图片处理

### 3. 存储结构
- **MinIO**: 图片按 `{table_name}/{uuid}.{extension}` 格式存储
- **Milvus**: 存储图片的 2048 维特征向量
- **MySQL**: 存储元数据（milvus_id, object_name, customs_param, raw_url）

## 性能特点

### 优势
- **批量处理**: 减少数据库连接开销
- **异步执行**: 不阻塞主线程
- **进度监控**: 实时查看处理状态
- **错误隔离**: 单张图片失败不影响整体流程

### 注意事项
- **内存使用**: 每批会占用一定内存（100张图片的特征向量）
- **网络带宽**: 需要足够的带宽上传图片到 MinIO
- **存储空间**: 确保 MinIO 有足够的存储空间

## 与原有接口的区别

| 特性 | 原有接口 `/pic-search/load-directory` | 新接口 `/pic-search/load-directory-minio` |
|------|--------------------------------------|-------------------------------------------|
| 图片存储 | 本地文件系统 | MinIO 对象存储 |
| 向量索引 | ✅ | ✅ |
| 数据库记录 | ✅ | ✅ |
| 扩展性 | 有限 | 高（支持百万级图片） |
| 分布式支持 | ❌ | ✅ |
| 备份恢复 | 复杂 | 简单 |

## 适用场景

### 推荐使用场景
1. **大规模图片迁移**: 将现有本地图片库迁移到 MinIO
2. **新项目初始化**: 批量导入初始图片数据集
3. **数据备份**: 将本地图片备份到对象存储
4. **分布式部署**: 支持多服务器部署架构

### 不推荐使用场景
1. **实时上传**: 单张图片的实时上传（使用 `/pic-search/pic-upload-minio`）
2. **小规模测试**: 少量图片测试（使用原有接口即可）

## 监控和调试

### 日志监控
- 处理进度: `Processing image X/Y: filename`
- 成功信息: `Successfully processed image X: object_name`
- 批次信息: `Batch inserted X images to Milvus and MySQL`
- 错误信息: `Error processing image path: error_message`

### 进度查询
```bash
# 查询当前进度
curl "http://localhost:5001/pic-search/load-directory-progress"

# 查看日志文件
tail -f logs/milvus-*.log
```

## 故障排除

### 常见问题

1. **目录不存在**
   ```
   错误: The directory /data/xxx does not exist
   解决: 检查 pic_location 参数是否正确
   ```

2. **MinIO 连接失败**
   ```
   错误: MinIO 客户端初始化失败
   解决: 检查 MinIO 服务是否启动，网络连接是否正常
   ```

3. **存储空间不足**
   ```
   错误: 上传图片到 MinIO 失败
   解决: 检查 MinIO 存储空间是否充足
   ```

4. **权限问题**
   ```
   错误: 无法读取图片文件
   解决: 检查文件读取权限
   ```

### 性能优化建议

1. **调整批次大小**: 根据服务器内存调整 `batch_size`
2. **网络优化**: 确保 MinIO 服务器网络性能
3. **并发控制**: 避免同时运行多个批量加载任务
4. **资源监控**: 监控 CPU、内存、网络使用情况

## 总结

新的 `/pic-search/load-directory-minio` 接口为大规模图片处理提供了完整的解决方案，支持从本地图片目录批量迁移到 MinIO 对象存储，同时创建向量索引和数据库记录。这个接口特别适合需要处理百万级图片的场景，提供了良好的扩展性和可靠性。 