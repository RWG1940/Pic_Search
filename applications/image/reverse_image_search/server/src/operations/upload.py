import sys
from config import DEFAULT_TABLE
from logs import LOGGER
from milvus_helpers import MilvusHelper
from mysql_helpers import MySQLHelper
from encode import Resnet50

def do_upload(table_name: str, img_path: str, customs_param: str, raw_url: str, model: Resnet50, milvus_client: MilvusHelper,
               mysql_cli: MySQLHelper):
     try:
         if not table_name:
             table_name = DEFAULT_TABLE
         if not milvus_client.has_collection(table_name):
             milvus_client.create_collection(table_name)
             milvus_client.create_index(table_name)
         feat = model.resnet50_extract_feat(img_path)
         ids = milvus_client.insert(table_name, [feat])
         mysql_cli.create_mysql_table(table_name)
         data = [(str(ids[0]), img_path, customs_param, raw_url)]
         mysql_cli.load_data_to_mysql(table_name, data)
         return ids[0]
     except Exception as e:
         LOGGER.error(f"Error with upload : {e}")
         sys.exit(1)

def do_upload_minio(commodity_id, table_name: str, object_name: str, customs_param: str, raw_url: str, model: Resnet50,
              milvus_client: MilvusHelper,
              mysql_cli: MySQLHelper, temp_img_path: str = None):
    """
    上传图片数据到 Milvus 和 MySQL

    Args:
        table_name: 表名
        object_name: MinIO 对象名称（原来的 img_path）
        customs_param: 自定义参数
        raw_url: 原始图片URL
        model: ResNet50 模型
        milvus_client: Milvus 客户端
        mysql_cli: MySQL 客户端
        temp_img_path: 临时图片路径（用于特征提取）
    """
    try:
        if not table_name:
            table_name = DEFAULT_TABLE
        if not milvus_client.has_collection(table_name):
            milvus_client.create_collection(table_name)
            milvus_client.create_index(table_name)

        # 使用临时文件路径进行特征提取
        img_path_for_feature = temp_img_path if temp_img_path else object_name
        feat = model.resnet50_extract_feat(img_path_for_feature)
        ids = milvus_client.insert(table_name, [feat])
        mysql_cli.create_mysql_table(table_name)

        # 在数据库中存储 MinIO 对象名，而不是本地路径
        data = [(str(ids[0]), object_name, customs_param, raw_url,commodity_id)]
        mysql_cli.load_data_to_mysql(table_name, data)
        return ids[0]
    except Exception as e:
        LOGGER.error(f"Error with upload : {e}")
        sys.exit(1)


def create_table(table_name: str, milvus_client: MilvusHelper, mysql_cli: MySQLHelper):
    try:
        if not table_name:
            table_name = DEFAULT_TABLE
        if not milvus_client.has_collection(table_name):
            milvus_client.create_collection(table_name)
            milvus_client.create_index(table_name)
        mysql_cli.create_mysql_table(table_name)
    except Exception as e:
        LOGGER.error(f"Error with creating table : {e}")
        sys.exit(1)