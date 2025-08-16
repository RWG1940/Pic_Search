import sys
import os
from diskcache import Cache
from config import DEFAULT_TABLE
from logs import LOGGER
from milvus_helpers import MilvusHelper
from mysql_helpers import MySQLHelper
from encode import Resnet50
import uuid

# 获取指定目录下的所有图片文件
def get_image_paths(path):
    pics = []
    for f in os.listdir(path):
        if ((f.endswith(extension) for extension in
             ['.png', '.jpg', '.jpeg', '.PNG', '.JPG', '.JPEG']) and not f.startswith('.DS_Store')):
            pics.append(os.path.join(path, f))
    return pics


# 使用Resnet50模型提取图片特征
def extract_features(img_dir, model):
    try:
        cache = Cache('./tmp')
        feats = []
        names = []
        img_list = get_image_paths(img_dir)
        total = len(img_list)
        cache['total'] = total
        for i, img_path in enumerate(img_list):
            try:
                norm_feat = model.resnet50_extract_feat(img_path)
                feats.append(norm_feat)
                names.append(img_path.encode())
                cache['current'] = i + 1
                LOGGER.info(f"Extracting feature from image No. {i + 1} , {total} images in total")
            except Exception as e:
                LOGGER.error(f"Error with extracting feature from image {e}")
                continue
        return feats, names
    except Exception as e:
        LOGGER.error(f"Error with extracting feature from image {e}")
        sys.exit(1)



# 格式化数据为MySQL插入格式
def format_data(ids, names, image_paths):
    data = []
    for i, n, path in zip(ids, names, image_paths):
        # 使用 uuid 生成一个唯一的 raw_url
        raw_url = generate_raw_url(path)
        
        # customs_param 可以设置为 None 或空字符串，根据你的需求
        customs_param = None  # 或者 custom_param = "" 为空字符串
        
        data.append((str(i), n, customs_param, raw_url))  # 为每条记录增加 customs_param
    return data


# 使用 UUID 生成 raw_url
def generate_raw_url(image_path):
    # 生成一个唯一的 UUID
    unique_id = str(uuid.uuid4())  # 创建一个随机的 UUID
    # 假设你想把 UUID 转换为 URL 并且附加在图片路径后面
    base_url = 'abc'
    return f"{base_url}{unique_id}.jpg"  # 假设所有图片是 .jpg 格式


# 执行加载操作
def do_load(table_name: str, image_dir: str, model: Resnet50, milvus_client: MilvusHelper, mysql_cli: MySQLHelper):
    if not table_name:
        table_name = DEFAULT_TABLE
    if not milvus_client.has_collection(table_name):
        milvus_client.create_collection(table_name)
        milvus_client.create_index(table_name)
    
    # 提取图像特征和路径
    vectors, names = extract_features(image_dir, model)
    image_paths = get_image_paths(image_dir)  # 获取图片路径列表
    
    ids = milvus_client.insert(table_name, vectors)
    
    mysql_cli.create_mysql_table(table_name)
    
    # 这里传入 image_paths 给 format_data 函数
    mysql_cli.load_data_to_mysql(table_name, format_data(ids, names, image_paths))
    
    return len(ids)


# 执行加载操作到 MinIO
def do_load_to_minio(table_name: str, image_dir: str, model: Resnet50, milvus_client: MilvusHelper, 
                     mysql_cli: MySQLHelper, minio_cli):
    """
    将本地图片目录加载到 MinIO 并创建向量索引
    
    Args:
        table_name: 表名
        image_dir: 本地图片目录路径
        model: ResNet50 模型
        milvus_client: Milvus 客户端
        mysql_cli: MySQL 客户端
        minio_cli: MinIO 客户端
    """
    if not table_name:
        table_name = DEFAULT_TABLE
    
    try:
        # 创建 Milvus 集合和索引
        if not milvus_client.has_collection(table_name):
            milvus_client.create_collection(table_name)
            milvus_client.create_index(table_name)
            LOGGER.info(f"Created Milvus collection and index for table: {table_name}")
        
        # 创建 MySQL 表
        mysql_cli.create_mysql_table(table_name)
        LOGGER.info(f"Created MySQL table for table: {table_name}")
        
        # 获取所有图片路径
        image_paths = get_image_paths(image_dir)
        total_images = len(image_paths)
        
        if total_images == 0:
            LOGGER.warning(f"No images found in directory: {image_dir}")
            return 0
        
        LOGGER.info(f"Found {total_images} images in directory: {image_dir}")
        
        # 初始化缓存
        cache = Cache('./tmp')
        cache['total'] = total_images
        cache['current'] = 0
        
        # 批量处理图片
        batch_size = 100  # 每批处理100张图片
        all_vectors = []
        all_object_names = []
        all_customs_params = []
        all_raw_urls = []
        
        for i, img_path in enumerate(image_paths):
            try:
                # 更新进度
                cache['current'] = i + 1
                LOGGER.info(f"Processing image {i + 1}/{total_images}: {os.path.basename(img_path)}")
                
                # 提取特征
                norm_feat = model.resnet50_extract_feat(img_path)
                all_vectors.append(norm_feat)
                
                # 上传到 MinIO
                with open(img_path, 'rb') as f:
                    img_content = f.read()
                
                # 获取文件扩展名
                file_extension = os.path.splitext(img_path)[1] or ".jpg"
                
                # 上传到 MinIO
                object_name, presigned_url = minio_cli.upload_image(img_content, table_name, file_extension)
                all_object_names.append(object_name)
                
                # 生成自定义参数和原始URL
                customs_param = None  # 可以根据需要设置
                raw_url = generate_raw_url(img_path)
                all_customs_params.append(customs_param)
                all_raw_urls.append(raw_url)
                
                LOGGER.info(f"Successfully processed image {i + 1}: {object_name}")
                
                # 批量插入到 Milvus
                if len(all_vectors) >= batch_size or i == total_images - 1:
                    # 插入向量到 Milvus
                    ids = milvus_client.insert(table_name, all_vectors)
                    
                    # 准备 MySQL 数据
                    mysql_data = []
                    for j, (milvus_id, obj_name, custom_param, raw_url) in enumerate(zip(ids, all_object_names, all_customs_params, all_raw_urls)):
                        mysql_data.append((str(milvus_id), obj_name, custom_param, raw_url))
                    
                    # 插入到 MySQL
                    mysql_cli.load_data_to_mysql(table_name, mysql_data)
                    
                    LOGGER.info(f"Batch inserted {len(ids)} images to Milvus and MySQL")
                    
                    # 清空批次数据
                    all_vectors = []
                    all_object_names = []
                    all_customs_params = []
                    all_raw_urls = []
                
            except Exception as e:
                LOGGER.error(f"Error processing image {img_path}: {e}")
                continue
        
        LOGGER.info(f"Successfully loaded {total_images} images to MinIO, Milvus, and MySQL for table: {table_name}")
        return total_images
        
    except Exception as e:
        LOGGER.error(f"Error in do_load_to_minio: {e}")
        raise e

