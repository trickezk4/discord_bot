import discord
from discord.ext import commands, tasks
from discord import app_commands
import aiomysql
import os
import random
from dotenv import load_dotenv

# 1. Nhập hàm keep_alive từ file keep_alive.py
from keep_alive import keep_alive 

# 2. Bật Web server lên trước
keep_alive()


# Tải các biến môi trường từ file .env (chứa Token và thông tin DB)
load_dotenv()

# --- CẤU HÌNH CƠ BẢN ---
# Intents là cách bạn xin phép Discord cho bot được đọc tin nhắn, quản lý thành viên...
intents = discord.Intents.default()
intents.message_content = True # Bắt buộc phải có để bot đọc được nội dung user chat
intents.members = True         # Bắt buộc để bot có thể thêm/xóa Role của user

# Khởi tạo bot. command_prefix không quan trọng lắm vì ta sẽ dùng Slash Commands (/)
bot = commands.Bot(command_prefix="!", intents=intents)

# Thông tin cấu hình (Thay bằng ID thật trên server của bạn)
PUNISH_ROLE_ID = 1522566739626295336  # ID của Role [Đang bị phạt]
PUNISH_CHANNEL_ID = 1522566591756111913 # ID của kênh #phong-giam-xep

# Danh sách các câu phạt mặc định nếu Admin không tự nhập
DEFAULT_PHRASES = [
    "Tôi xin lỗi vì đã vi phạm nội quy server.",
    "Tôi hứa sẽ chú ý ngôn từ của mình hơn.",
    "Tôi sẽ rút kinh nghiệm sâu sắc lần này."
]

# --- HÀM KẾT NỐI DATABASE ---
# Sử dụng pool kết nối để tối ưu hiệu suất, tái sử dụng kết nối thay vì mở/đóng liên tục
async def get_db_pool():
    return await aiomysql.create_pool(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT')),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        db=os.getenv('DB_NAME'),
        autocommit=True # Tự động lưu thay đổi vào DB
    )

# --- TÁC VỤ CHẠY NGẦM: GIỮ DATABASE LUÔN THỨC ---
@tasks.loop(hours=1)
async def keep_db_alive():
    # Kiểm tra xem pool DB đã được tạo chưa để tránh lỗi khi bot vừa bật lên
    if hasattr(bot, 'db_pool'):
        try:
            async with bot.db_pool.acquire() as conn:
                async with conn.cursor() as cur:
                    # Chạy một câu lệnh SQL vô nghĩa và tốn ít tài nguyên nhất
                    await cur.execute("SELECT 1")
                    # Lấy kết quả ra (không để làm gì, chỉ để DB biết là có tương tác)
                    await cur.fetchone()
            print("🔄 [System] Đã ping Database để giữ kết nối luôn mở.")
        except Exception as e:
            print(f"⚠️ [Warning] Lỗi khi ping DB: {e}")

# --- SỰ KIỆN KHI BOT KHỞI ĐỘNG XONG ---
@bot.event
async def on_ready():
    print(f'✅ Bot {bot.user} đã online và sẵn sàng phục vụ!')
    # Khởi tạo pool kết nối database và lưu vào biến của bot để dùng ở các nơi khác
    bot.db_pool = await get_db_pool()
    
    # Đồng bộ Slash Commands với Discord (bắt buộc để các lệnh / hiện lên)
    try:
        synced = await bot.tree.sync()
        print(f"🔄 Đã đồng bộ {len(synced)} lệnh Slash Commands.")
    except Exception as e:
        print(f"❌ Lỗi đồng bộ lệnh: {e}")

    # Khởi động bộ đếm giờ ping Database
    if not keep_db_alive.is_running():
        keep_db_alive.start()


# --- LỆNH 1: /phat ---
@bot.tree.command(name="tungay", description="Phạt user chép phạt vào phòng giam")
@app_commands.describe(
    user="Người bị phạt", 
    so_lan="Số lần phải chép", 
    cau_chep="Câu chép phạt (Bỏ trống sẽ chọn ngẫu nhiên)"
)
# Kiểm tra quyền: Chỉ người có quyền "Manage Roles" (Quản lý vai trò) mới được dùng lệnh này
@app_commands.checks.has_permissions(manage_roles=True)
async def phat(interaction: discord.Interaction, user: discord.Member, so_lan: int, cau_chep: str = None):
    # Trả lời ngay lập tức để Discord không báo "Interaction failed" (Bot có 3 giây để phản hồi)
    await interaction.response.defer()

    # 1. Chuẩn bị câu phạt
    phrase_to_type = cau_chep if cau_chep else random.choice(DEFAULT_PHRASES)

    # 2. Cập nhật Database
    async with bot.db_pool.acquire() as conn:
        async with conn.cursor() as cur:
            # Dùng REPLACE INTO (hoặc INSERT ON DUPLICATE KEY UPDATE) 
            # để lỡ user đang bị phạt mà admin phạt tiếp thì sẽ ghi đè án mới
            await cur.execute(
                "REPLACE INTO punishments (user_id, lines_left, phrase) VALUES (%s, %s, %s)",
                (user.id, so_lan, phrase_to_type)
            )

    # Trước khi chạy dòng await user.add_roles(role_phat)
    # Hãy thêm đoạn này:
    
    bot_member = interaction.guild.get_member(bot.user.id)
    my_top_role = bot_member.top_role
    target_role = interaction.guild.get_role(PUNISH_ROLE_ID)
    
    print(f"--- DEBUG PERMISSION ---")
    print(f"Bot Top Role: {my_top_role.name} (Pos: {my_top_role.position})")
    print(f"Target Role: {target_role.name} (Pos: {target_role.position})")
    
    if my_top_role.position <= target_role.position:
        print("❌ LỖI: Role của Bot thấp hơn hoặc bằng Role Phạt!")
    else:
        print("✅ Bot đủ quyền theo thứ tự Role.")

    # 3. Gán Role cho user
    role_phat = interaction.guild.get_role(PUNISH_ROLE_ID)
    if role_phat:
        await user.add_roles(role_phat)

# --- TÍNH NĂNG MỚI: XỬ LÝ VOICE CHANNEL ---
    # Kiểm tra xem user có đang ngồi trong bất kỳ kênh Voice nào không
    if user.voice: #and user.voice.channel:
        try:
            # Lệnh này sẽ ngắt kết nối user khỏi kênh thoại hiện tại (dùng khi muốn block theo role)
        #     await user.move_to(None)
        # except discord.Forbidden:
        #     # Bỏ qua nếu bot thiếu quyền "Move Members" trên server
        #     print(f"Không có quyền ngắt kết nối Voice của {user.name}")
            # Mute user luôn (Hiện mic muted đỏ)
            await user.edit(mute=True) 
        except discord.Forbidden:
            print(f"Bot thiếu quyền Mute đối với {user.name}")

    # 4. Thông báo kết quả tại kênh gõ lệnh (Kênh của Admin)
    await interaction.followup.send(
        f"🔨 Đã đày {user.mention} vào phòng giam. Tuyên án **{so_lan}** năm!"
    )

    # 5. Gửi thông báo VÀO THẲNG PHÒNG GIAM để user khỏi quên
    phong_giam = bot.get_channel(PUNISH_CHANNEL_ID)
    if phong_giam:
        await phong_giam.send(
            f"{user.mention} Bạn đã được nhà nước bao nuôi {so_lan} năm!\n"
            f"🚨 Hãy chăm chỉ cải tạo để được tái nghiện với cộng đồng:\n"
            f"👉 `{phrase_to_type}`\n"
        )


# --- LỆNH 2: /anxa ---
@bot.tree.command(name="anxa", description="Tha bổng user trước thời hạn")
@app_commands.checks.has_permissions(manage_roles=True)
async def anxa(interaction: discord.Interaction, user: discord.Member):
    await interaction.response.defer()

    # 1. Xóa user khỏi Database
    async with bot.db_pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("DELETE FROM punishments WHERE user_id = %s", (user.id,))
            deleted_rows = cur.rowcount # Kiểm tra xem có thực sự xóa ai không

    if deleted_rows == 0:
        await interaction.followup.send(f"⚠️ {user.mention} hiện tại không có án phạt nào.", ephemeral=True)
        return

    # 2. Tháo Role
    role_phat = interaction.guild.get_role(PUNISH_ROLE_ID)
    if role_phat:
        await user.remove_roles(role_phat)

    # 3. MỞ LẠI MICRO NẾU ĐANG TRONG VOICE
    if user.voice:
        try:
            await user.edit(mute=False)
        except discord.Forbidden:
            print(f"Lỗi khi /anxa")


    # 3. Thông báo
    await interaction.followup.send(f"🕊️ {user.mention} đã nhận được sự khoan hồng từ Chính quyền và được thả tự do!")


# --- SỰ KIỆN: LẮNG NGHE TIN NHẮN TẠI PHÒNG GIAM ---
@bot.event
async def on_message(message: discord.Message):
    # Bỏ qua tin nhắn do chính bot gửi để tránh bot tự chat với chính mình (loop)
    if message.author.bot:
        return

    # Chỉ xử lý nếu tin nhắn nằm đúng trong kênh phòng giam
    if message.channel.id == PUNISH_CHANNEL_ID:
        
        async with bot.db_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                # Kiểm tra xem user này có đang có án phạt trong DB không
                await cur.execute("SELECT * FROM punishments WHERE user_id = %s", (message.author.id,))
                record = await cur.fetchone()

                if record:
                    required_phrase = record['phrase']
                    lines_left = record['lines_left']

                    # So sánh nội dung tin nhắn (Bỏ đi khoảng trắng ở 2 đầu và không phân biệt hoa/thường)
                    if message.content.strip().lower() == required_phrase.lower():
                        lines_left -= 1 # Trừ đi 1 lần

                        if lines_left > 0:
                            # Cập nhật lại DB nếu chưa chép xong
                            await cur.execute("UPDATE punishments SET lines_left = %s WHERE user_id = %s", (lines_left, message.author.id))
                            # Thả reaction check mark (✅) để user biết đã được tính
                            # await message.add_reaction("✅")
                            # Gửi message để user biết 
                            await message.channel.send(
                                f"✅ Cải tạo tốt, bạn được giảm án 1 năm!\n"
                                f":timer: Bạn còn lại {lines_left} năm tù!\n"
                                )
                        else:
                            # Nếu đã về 0 -> Xong án phạt
                            # Xóa khỏi DB
                            await cur.execute("DELETE FROM punishments WHERE user_id = %s", (message.author.id,))
                            
                            # Tháo Role
                            role_phat = message.guild.get_role(PUNISH_ROLE_ID)
                            if role_phat:
                                await message.author.remove_roles(role_phat)
                            
                            # MỞ LẠI MICRO NẾU ĐANG TRONG VOICE
                            if message.author.voice:
                                try:
                                    await message.author.edit(mute=False)
                                except discord.Forbidden:
                                    print(f"Lỗi khi đang phạt")

                            # Thông báo chúc mừng
                            await message.channel.send(f"🎉 Chúc mừng {message.author.mention} đã mãn hạn và được tái hòa nhập cộng đồng!")
                    else:
                        # Nếu chép sai, thả reaction dấu X
                        await message.add_reaction("❌")

# Chạy bot bằng Token lấy từ file .env
bot.run(os.getenv('DISCORD_TOKEN'))