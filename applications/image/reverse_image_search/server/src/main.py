import uvicorn
import os
from diskcache import Cache
from fastapi import FastAPI, File, UploadFile, Query
from fastapi.param_functions import Form
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import FileResponse
from encode import Resnet50
from milvus_helpers import MilvusHelper
from mysql_helpers import MySQLHelper
from config import TOP_K, UPLOAD_PATH
from operations.load import do_load, do_load_to_minio
from operations.upload import do_upload, create_table,do_upload_minio
from operations.search import do_search
from operations.count import do_count
from operations.drop import do_drop
from operations.delete_by_id import do_delete_by_id
from operations.get_all import do_get_all
from logs import LOGGER
from pydantic import BaseModel
from typing import List, Optional
import uuid
import requests
import aiofiles
from fastapi import BackgroundTasks
from minio_helpers import MinioHelper

app = FastAPI()
origins = ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
MODEL = Resnet50()
MILVUS_CLI = MilvusHelper()
MYSQL_CLI = MySQLHelper()
MINIO_CLI = MinioHelper()

# 生成系统默认上传图片的文件夹
if not os.path.exists(UPLOAD_PATH):
    os.makedirs(UPLOAD_PATH)
    LOGGER.info(f"新创建服务器图库目录:{UPLOAD_PATH}")


# 定义参数模型
class Item(BaseModel):
    table_name: str
    pic_location: str


class ResponseModel(BaseModel):
    status: bool
    message: str
    data: Optional[dict] = None


@app.get('/pic-search/alone-img')
def get_img(image_path):
    """
            直接获取图库中的图片by image_path

            ---
            提示:
              - 需要传入参数（图片在服务器中的物理路径）: image_path
              - 响应解释:
    """
    try:
        return ResponseModel(status=True, message="成功获取图片", data={"file": FileResponse(image_path)})
    except Exception as e:
        LOGGER.error(f"Get image error: {e}")
        return ResponseModel(status=False, message=str(e))


@app.get('/pic-search/get-img')
def get_img(img_id: str, pic_table: str):
    """
            直接获取图库中的图片by img_id、table_name

            ---
            提示:
              - 需要传入参数（图片id）: img_id
              - 响应解释:
    """
    try:
        # 从 MySQL 中获取图片路径
        image_path = MYSQL_CLI.get_image_path_by_id(pic_table, img_id)
        if not image_path:
            return ResponseModel(status=False, message="图片不存在或已被删除")

        return FileResponse(image_path)
    except Exception as e:
        LOGGER.error(f"Get image error: {e}")
        return ResponseModel(status=False, message=str(e))


@app.get('/pic-search/get-img-minio')
def get_img(img_id: str, pic_table: str):
    """
            获取图片url

            ---
            提示:
              - 使用图库名、图片id来获取minio中的图库图片
            """
    try:
        # 从 MySQL 中获取图片路径（现在是 MinIO 对象名）
        object_name = MYSQL_CLI.get_image_path_by_id(pic_table, img_id)
        if not object_name:
            return ResponseModel(status=False, message="图片不存在或已被删除")

        # 从 MinIO 获取预签名 URL 并直接返回
        presigned_url = MINIO_CLI.get_presigned_url(object_name)
        return ResponseModel(status=True, message="成功获取图片URL", data={"image_url": presigned_url})

    except Exception as e:
        LOGGER.error(f"Get image error: {e}")
        return ResponseModel(status=False, message=str(e))


@app.get('/pic-search/get-img-minio-content')
def get_img_content(img_id: str, pic_table: str):
    """
            直接获取minio的图库中的图片内容

            ---
            提示:
              - 获取minio中的图库图片内容（直接返回图片数据）
            """
    try:
        # 从 MySQL 中获取图片路径（现在是 MinIO 对象名）
        object_name = MYSQL_CLI.get_image_path_by_id(pic_table, img_id)
        if not object_name:
            return ResponseModel(status=False, message="图片不存在或已被删除")

        # 从 MinIO 下载图片内容并直接返回
        image_content = MINIO_CLI.download_image(object_name)
        from starlette.responses import Response
        return Response(content=image_content, media_type="image/jpeg")

    except Exception as e:
        LOGGER.error(f"Get image content error: {e}")
        return ResponseModel(status=False, message=str(e))


@app.get('/pic-search/load-directory-progress')
def get_progress(cache_path: str = './tmp'):
    """
                获取图片加载进度

                ---
                提示:
                  - 无需参数
                  - 说明: 当你使用->服务器已有图库加载<-这个接口时，将返回加载进度
                  - 响应解释：
    """
    try:
        cache = Cache(cache_path)
        progress = {
            "current": cache.get('current', 0),
            "total": cache.get('total', 0)
        }
        return ResponseModel(status=True, message="成功获取加载进度", data=progress)
    except Exception as e:
        LOGGER.error(f"Get progress error: {e}")
        return ResponseModel(status=False, message=str(e))


@app.post('/pic-search/load-directory')
async def load_images(item: Item, background_tasks: BackgroundTasks):
    """
                服务器已有图库加载

                ---
                提示:
                    - 需传入参数：表名（指公司名，以它作为mysql表和milvus表的表名）：table_name、服务器图库的物理地址：pic_location
                    - 说明: 直接加载服务器图库中的图片，并初始化向量数据库、mysql数据库
                    - 响应解释：
    """
    try:
        # 确保 item.table_name 和 item.pic_location 都不为空
        if not item.table_name:
            return ResponseModel(status=False, message='Table name is required')

        if not item.pic_location:
            return ResponseModel(status=False, message='Pic location is required')

        # 拼接路径
        pic_path = os.path.join('/data', item.pic_location)
        print(item.pic_location)
        # 检查路径是否存在
        if not os.path.exists(pic_path):
            return ResponseModel(status=False, message=f"The directory {pic_path} does not exist.")

        # 异步执行长时间操作
        background_tasks.add_task(do_load, item.table_name, pic_path, MODEL, MILVUS_CLI, MYSQL_CLI)

        return ResponseModel(status=True, message="图片加载任务已开始处理")
    except Exception as e:
        LOGGER.error(e)
        return ResponseModel(status=False, message=str(e))


@app.post('/pic-search/load-directory-minio')
async def load_images_to_minio(item: Item, background_tasks: BackgroundTasks):
    """
                服务器已有图库加载到 MinIO

                ---
                提示:
                    - 需传入参数：表名（指公司名，以它作为mysql表和milvus表的表名）：table_name、服务器图库的物理地址：pic_location
                    - 说明: 将服务器图库中的图片上传到 MinIO，并初始化向量数据库、mysql数据库
                    - 响应解释：
    """
    try:
        # 确保 item.table_name 和 item.pic_location 都不为空
        if not item.table_name:
            return ResponseModel(status=False, message='Table name is required')

        if not item.pic_location:
            return ResponseModel(status=False, message='Pic location is required')

        # 拼接路径
        pic_path = os.path.join('/data', item.pic_location)
        print(f"开始加载图片到 MinIO: {pic_path}")
        
        # 检查路径是否存在
        if not os.path.exists(pic_path):
            return ResponseModel(status=False, message=f"The directory {pic_path} does not exist.")

        # 异步执行长时间操作
        background_tasks.add_task(do_load_to_minio, item.table_name, pic_path, MODEL, MILVUS_CLI, MYSQL_CLI, MINIO_CLI)

        return ResponseModel(status=True, message="图片加载到 MinIO 任务已开始处理")
    except Exception as e:
        LOGGER.error(e)
        return ResponseModel(status=False, message=str(e))


@app.post('/pic-search/pic-upload')
async def upload_images(
        image: UploadFile = File(None),
        pic_url: Optional[str] = Form(None),
        table_name: str = Form(...),
        customs_param: Optional[str] = Form(None),
        commodity_id: str = Form(...)
):
    """
        上传图片并重命名为唯一文件名，存入服务器并写入数据库
        如果提供图片链接(pic_url)，则下载图片并保存到本地
    """
    print(f"将上传的信息 {table_name} #### {customs_param} #### {pic_url}")
    try:
        if not table_name:
            return ResponseModel(status=False, message="上传失败！输入的表名为空")

        # 创建目录（如果不存在）
        save_dir = f"/data/{table_name}"
        if not os.path.exists(save_dir):
            os.makedirs(save_dir)
            LOGGER.info(f"新创建公司图库，位置为:{save_dir}")

        # 创建数据库表 （如果不存在）
        create_table(table_name, MILVUS_CLI, MYSQL_CLI)

        flag = MYSQL_CLI.get_url_id_by_table_name(table_name, pic_url, commodity_id)
        if flag:
            return ResponseModel(status=True, message="已存在此图", data={"imgId": str(flag)})

        # 如果没有上传图片也没有提供图片链接，返回错误
        if image is None and pic_url is None:
            return ResponseModel(status=False, message='您未上传图片，也没有提供图片链接')

        # 初始化 img_path 以确保变量被赋值
        img_path = None

        # 选择图片来源：上传文件或图片链接
        if image is not None:
            print(f"将上传的图片 {image.filename} 保存到服务器路径 {save_dir}")
            # 上传图片
            suffix = os.path.splitext(image.filename)[1]  # 获取扩展名
            unique_filename = f"{uuid.uuid4().hex}{suffix}"
            img_path = os.path.join(save_dir, unique_filename)

            # 保存图片到服务器
            content = await image.read()
            # with open(img_path, "wb+") as f:
            #    f.write(content)
            async with aiofiles.open(img_path, "wb+") as f:
                await f.write(content)
            LOGGER.info(f"成功上传图片至指定路径, 图片Id: {unique_filename}，位置: {img_path}")

        elif pic_url:
            print(f"将上传的图片链接 {pic_url} 保存到服务器路径 {save_dir}")
            existing_milvus_id = MYSQL_CLI.get_milvus_id_by_pic_url(table_name, pic_url)
            if existing_milvus_id:
                # 如果已存在，直接返回已有的 milvus_id
                # return "imgId: " + str(existing_milvus_id)
                return ResponseModel(status=True, message="已存在此图", data={"imgId": str(existing_milvus_id)})

            # 下载图片
            suffix = os.path.splitext(pic_url)[1]  # 获取图片的扩展名
            unique_filename = f"{uuid.uuid4().hex}{suffix}"
            img_path = os.path.join(save_dir, unique_filename)

            # 下载图片并保存到本地
            img_data = requests.get(pic_url)
            if img_data.status_code == 200:
                with open(img_path, "wb") as f:
                    f.write(img_data.content)
                LOGGER.info(f"成功下载图片至指定路径, 图片Id: {unique_filename}，位置: {img_path}")
            else:
                return ResponseModel(status=False, message=f"图片链接无法访问: {pic_url}")

        if img_path is None:
            return ResponseModel(status=False, message="图片路径未正确赋值")

        # 插入数据库
        img_id = do_upload(table_name, img_path, customs_param, pic_url, MODEL, MILVUS_CLI, MYSQL_CLI)
        LOGGER.info(f"成功上传图片至数据库, 图片Id: {img_id}，位置: {img_path}")

        return ResponseModel(status=True, message="成功上传图片", data={"imgId": str(img_id)})
    except Exception as e:
        LOGGER.error(e)
        return ResponseModel(status=False, message=str(e))


@app.post('/pic-search/pic-upload-minio')
async def upload_images(
        image: UploadFile = File(None),
        pic_url: Optional[str] = Form(None),
        table_name: str = Form(...),
        customs_param: Optional[str] = Form(None),
        commodity_id: str = Form(...),
):
    """
    上传图片并重命名为唯一文件名，存入服务器并写入数据库
    如果提供图片链接(pic_url)，则下载图片并保存到本地
    使用了minio保存图片
    """
    print(f"将上传的信息 {table_name} #### {customs_param} #### {pic_url}")
    try:
        if not table_name:
            return ResponseModel(status=False, message="上传失败！输入的表名为空")

        # 创建数据库表 （如果不存在）
        create_table(table_name, MILVUS_CLI, MYSQL_CLI)

        flag = MYSQL_CLI.get_url_id_by_table_name(table_name, pic_url, commodity_id)
        if flag:
            return ResponseModel(status=True, message="已存在此图", data={"imgId": str(flag)})

        # 如果没有上传图片也没有提供图片链接，返回错误
        if image is None and pic_url is None:
            return ResponseModel(status=False, message='您未上传图片，也没有提供图片链接')

        # 初始化变量
        object_name = None
        img_content = None

        # 选择图片来源：上传文件或图片链接
        if image is not None:
            print(f"将上传的图片 {image.filename} 保存到 MinIO")
            # 读取图片内容
            img_content = await image.read()
            suffix = os.path.splitext(image.filename)[1] or ".jpg"

            # 上传到 MinIO
            object_name, presigned_url = MINIO_CLI.upload_image(img_content, table_name, suffix)
            LOGGER.info(f"成功上传图片至 MinIO, 对象名: {object_name}")

        elif pic_url:
            print(f"将从图片链接 {pic_url} 下载并保存到 MinIO")
            # 检查是否已存在（基于 pic_url）
            existing_milvus_id = MYSQL_CLI.get_milvus_id_by_pic_url(table_name, pic_url)
            if existing_milvus_id:
                return ResponseModel(status=True, message="已存在此图", data={"imgId": str(existing_milvus_id)})

            # 下载图片
            img_data = requests.get(pic_url)
            if img_data.status_code == 200:
                img_content = img_data.content
                suffix = os.path.splitext(pic_url)[1] or ".jpg"

                # 上传到 MinIO
                object_name, presigned_url = MINIO_CLI.upload_image(img_content, table_name, suffix)
                LOGGER.info(f"成功下载并上传图片至 MinIO, 对象名: {object_name}")
            else:
                return ResponseModel(status=False, message=f"图片链接无法访问: {pic_url}")

        if object_name is None:
            return ResponseModel(status=False, message="图片上传失败")

        # 将图片内容保存到临时文件用于特征提取
        temp_img_path = os.path.join(UPLOAD_PATH, f"temp_{uuid.uuid4().hex}.jpg")
        with open(temp_img_path, "wb") as f:
            f.write(img_content)

        try:
            # 插入数据库（使用 MinIO 对象名作为路径）
            img_id = do_upload_minio(table_name, object_name, customs_param, pic_url, MODEL, MILVUS_CLI, MYSQL_CLI,
                               temp_img_path)
            LOGGER.info(f"成功上传图片至数据库, 图片Id: {img_id}，MinIO对象: {object_name}")

            return ResponseModel(status=True, message="成功上传图片", data={"imgId": str(img_id)})
        finally:
            # 清理临时文件
            if os.path.exists(temp_img_path):
                os.remove(temp_img_path)
        # return "imgId: " + str(img_id)
    except Exception as e:
        LOGGER.error(e)
        return ResponseModel(status=False, message=str(e))


@app.post('/pic-search/pic-find')
async def search_images(
        image: UploadFile = File(...),
        topk: int = Form(TOP_K),
        table_name: str = Form(..., description="部门向量数据库表名")
):
    """
                    图片搜索

                    ---
                    提示:
                      - 需传入参数：图片文件File：image、公司向量数据库表名：table_name、搜索结果数量：topk
                      - 说明: 搜索图片库中最相似的图片topk张
                      - 响应解释：
    """
    try:
        if MILVUS_CLI.has_collection(table_name) is False:
            return ResponseModel(status=False, message=f"表 {table_name} 不存在，请先创建表")
        print(f"将上传的信息 {table_name} #### {topk}")
        # 1. 保存上传的图片
        content = await image.read()
        img_path = os.path.join(UPLOAD_PATH, image.filename)
        with open(img_path, "wb+") as f:
            f.write(content)

        # 2. 搜索
        paths, distances, vids = do_search(table_name, img_path, topk, MODEL, MILVUS_CLI, MYSQL_CLI)

        # 3. 查询每个路径对应的customs_param
        results = []
        for path, distance in zip(paths, distances):
            customs_param = MYSQL_CLI.get_customs_param_by_path(table_name, path)

            # 将距离转换为相似度百分比  欧几里得距离 转 相似度
            similarity_value = max(0, min(100, 1 / (1 + distance) * 100))
            # 如果similarity_value在50%以下，则将similarity_value设置为0%
            if similarity_value < 50:
                similarity_value = 0

            # 保存每个结果的相似度值以及其他信息
            results.append({
                "imgId": vids[paths.index(path)],
                "similarity": similarity_value,  # 这里保留数值格式
                "customsParams": customs_param
            })

        # 4. 按相似度升序排序
        results.sort(key=lambda x: x["similarity"], reverse=True)

        # 将相似度转换为百分比字符串（可以在返回数据时进行转换）
        for result in results:
            # 如果相似度为0，则设置为0%
            if result["similarity"] == 0:
                result["similarity"] = "0%"
            else:
                # 保留两位小数并转换为百分比格式
                result["similarity"] = f"{result['similarity']:.2f}%"  # 转换为百分比格式

        LOGGER.info(f"成功在{table_name}中查询获取相似度图片!")
        return ResponseModel(status=True, message="成功搜索图片", data={"results": results})

    except Exception as e:
        LOGGER.error(e)
        return ResponseModel(status=False, message=str(e))


@app.post('/pic-search/pic-count')
async def count_images(table_name: str = None):
    """
                    公司所拥有的图片数量

                    ---
                    提示:
                      - 需传入参数：公司向量数据库表名：table_name
                      - 说明: 获取公司在服务器上的图库的数量
                      - 响应解释：
                    """
    try:
        num = do_count(table_name, MILVUS_CLI)
        LOGGER.info("Successfully count the number of images!")
        return ResponseModel(status=True, message="成功获取图片数量", data={"num": num})
    except Exception as e:
        LOGGER.error(e)
        return ResponseModel(status=False, message=str(e))


@app.post('/pic-search/pic-table-data-destroy')
async def drop_tables(table_name: str = Query(..., description="部门向量数据库表名")):
    """
                    删除公司数据库表，销毁在服务器上的图库

                    ---
                    提示:
                      - 需传入参数：部门向量数据库表名：table_name
                      - 说明: 删除公司mysql、milvus数据库表，删除公司在服务器上的图片
                      - 响应解释：
                    """
    try:
        if not table_name:
            return ResponseModel(status=False, message='Table name is required')

        status, message = do_drop(table_name, MILVUS_CLI, MYSQL_CLI)
        LOGGER.info(f"Successfully dropped table {table_name} in Milvus and MySQL!")
        return ResponseModel(status=status, message=message)
    except Exception as e:
        LOGGER.error(e)
        return ResponseModel(status=False, message=str(e))


@app.delete('/pic-search/pic-delete')
async def delete_by_id(table_name: str, milvus_id: str):
    """
                    删除图片

                    ---
                    提示:
                      - 需传入参数：部门向量数据库表名：table_name、图片id：milvus_id
                      - 说明: 根据图片id删除指定公司图库中的图片
                      - 响应解释：
                    """
    print(f"将上传的信息 {table_name} #### {milvus_id}")
    try:
        # 删除 MySQL 中的数据
        status = do_delete_by_id(table_name, milvus_id, MILVUS_CLI, MYSQL_CLI)

        if status:
            # 获取图片路径
            image_path = MYSQL_CLI.get_image_path_by_id(table_name, str(milvus_id))

            if image_path:
                # 删除本地数据（文件）
                if os.path.exists(image_path):
                    os.remove(image_path)
                    LOGGER.info(f"Successfully deleted local data (image) at {image_path}")
                else:
                    LOGGER.warning(f"Local file at {image_path} does not exist")

            LOGGER.info(f"Successfully deleted data with id:{milvus_id} from table:{table_name}")
            return ResponseModel(status=True, message="成功删除图片数据")
        else:
            return ResponseModel(status=False, message="删除数据失败")
    except Exception as e:
        LOGGER.error(f"Error: {e}")
        return ResponseModel(status=False, message=str(e))


@app.get('/pic-search/pic-data-page')
async def get_all_data(
        table_name: str,
        page: int = Query(1, ge=1, description="页码，从1开始"),
        size: int = Query(10, ge=1, le=100, description="每页数量，1-100之间")
):
    """
                    获取某公司图库所有数据，分页查询方式

                    ---
                    提示:
                      - 需传入参数：部门向量数据库表名：table_name、页码：page、每页数量：size
                    """
    try:
        data = do_get_all(table_name, MYSQL_CLI, page, size)
        LOGGER.info(f"成功获取公司图库分页数据:{table_name}, page:{page}, size:{size}")
        return ResponseModel(status=True, message="成功获取分页数据", data=data)
    except Exception as e:
        LOGGER.error(e)
        return ResponseModel(status=False, message=str(e))


if __name__ == '__main__':
    print("\033[1;32m===========图搜系统已启动=============\033[0m")
    uvicorn.run(app=app, host='0.0.0.0', port=5000)
