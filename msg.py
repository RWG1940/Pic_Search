import os
import pypff
import email
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from tkinter import Tk, filedialog, messagebox, Button, Entry, Label


def select_input_file():
    """选择输入的 MSG 文件"""
    input_file = filedialog.askopenfilename(filetypes=[("MSG Files", "*.msg")])
    if input_file:
        input_file_entry.delete(0, "end")
        input_file_entry.insert(0, input_file)


def select_output_directory():
    """选择输出目录"""
    output_dir = filedialog.askdirectory()
    if output_dir:
        output_dir_entry.delete(0, "end")
        output_dir_entry.insert(0, output_dir)


def convert_msg_to_eml():
    """开始转换 MSG 文件为 EML 文件"""
    msg_file = input_file_entry.get()
    output_dir = output_dir_entry.get()

    if not msg_file or not output_dir:
        messagebox.showerror("错误", "请输入有效的文件路径和输出目录！")
        return

    if not os.path.exists(msg_file):
        messagebox.showerror("错误", f"输入文件不存在：{msg_file}")
        return

    try:
        # 打开 MSG 文件
        msg_file_obj = pypff.file()
        msg_file_obj.open(msg_file)

        # 获取邮件的基本信息
        email_message = MIMEMultipart()
        email_message["From"] = msg_file_obj.get_message().get_sender_name()
        email_message["To"] = msg_file_obj.get_message().get_recipient_name()
        email_message["Subject"] = msg_file_obj.get_message().get_subject()

        # 获取邮件的主体内容（通常是纯文本或HTML）
        body = msg_file_obj.get_message().get_body_text()
        email_message.attach(MIMEText(body, "plain"))

        # 获取并添加附件
        attachments = msg_file_obj.get_message().get_attachments()
        for attachment in attachments:
            part = email.mime.base.MIMEBase('application', 'octet-stream')
            part.set_payload(attachment.data)
            part.add_header('Content-Disposition', 'attachment', filename=attachment.filename)
            email_message.attach(part)

        # 保存为 EML 文件
        base_name = os.path.splitext(os.path.basename(msg_file))[0]
        eml_file = os.path.join(output_dir, f"{base_name}.eml")
        with open(eml_file, "wb") as f:
            f.write(email_message.as_bytes())

        messagebox.showinfo("成功", f"转换成功！EML 文件已保存至：{eml_file}")

    except Exception as e:
        messagebox.showerror("错误", f"转换过程中出错：{e}")


# 创建主窗口
root = Tk()
root.title("MSG 转 EML 转换器")
root.geometry("500x300")

# 输入文件选择框
input_file_label = Label(root, text="选择 MSG 文件：")
input_file_label.pack(pady=10)
input_file_entry = Entry(root, width=40)
input_file_entry.pack(pady=5)
input_file_button = Button(root, text="浏览", command=select_input_file)
input_file_button.pack(pady=5)

# 输出文件夹选择框
output_dir_label = Label(root, text="选择输出目录：")
output_dir_label.pack(pady=10)
output_dir_entry = Entry(root, width=40)
output_dir_entry.pack(pady=5)
output_dir_button = Button(root, text="浏览", command=select_output_directory)
output_dir_button.pack(pady=5)

# 开始转换按钮
convert_button = Button(root, text="开始转换", command=convert_msg_to_eml)
convert_button.pack(pady=20)

# 运行主循环
root.mainloop()
