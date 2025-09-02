import asyncio
import os
import discord
from discord import app_commands
import google.generativeai as genai
from dotenv import load_dotenv
import io
from PIL import Image
import datetime
import json
import re
import requests
from bs4 import BeautifulSoup

# --- Setup and Configuration ---

load_dotenv()
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
ADMIN_CHANNEL_ID = os.getenv("ADMIN_CHANNEL_ID")
ADMIN_USER_ID = os.getenv("ADMIN_USER_ID")
HUGGING_FACE_API_TOKEN = os.getenv("HUGGING_FACE_API_TOKEN")

# --- API Key Rotation Setup ---
GEMINI_API_KEYS_STR = os.getenv("GEMINI_API_KEYS")
GEMINI_API_KEYS = [key.strip() for key in GEMINI_API_KEYS_STR.split(',')] if GEMINI_API_KEYS_STR else []
current_key_index = 0

# --- Paths and Directories ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SEEN_USERS_FILE = os.path.join(BASE_DIR, "seen_users.json")
TERMS_FILE = os.path.join(BASE_DIR, "terms.txt")
LOG_DIR = os.path.join(BASE_DIR, "chat_logs")

# --- Global Variables ---
MODEL = None
chat_sessions = {}
last_bot_messages = {}

# --- Tool Definitions ---

async def _async_send_discord_message(channel_name: str, content: str):
    target_channel = None
    for guild in client.guilds:
        for channel in guild.text_channels:
            if channel.name == channel_name:
                target_channel = channel
                break
        if target_channel:
            break
    if target_channel:
        try:
            sent_message = await target_channel.send(content)
            return sent_message
        except discord.errors.Forbidden:
            return None
        except Exception:
            return None
    return None

def send_discord_message(channel_name: str, content: str):
    """Gửi một tin nhắn văn bản đến một kênh Discord cụ thể bằng TÊN của kênh.
    Ví dụ: người dùng có thể yêu cầu "gửi tin nhắn 'chào mọi người' đến kênh #general".

    Args:
        channel_name (str): Tên của kênh cần gửi tin nhắn (ví dụ: 'general', 'random').
        content (str): Nội dung tin nhắn văn bản cần gửi.
    """
    try:
        future = asyncio.run_coroutine_threadsafe(_async_send_discord_message(channel_name, content), client.loop)
        return future.result(timeout=10)
    except Exception as e:
        return f"Error: {e}"

async def _async_send_dm_by_id(user_id: str, content: str):
    try:
        user = await client.fetch_user(int(user_id))
        if user:
            await user.send(content)
            return f"Successfully sent DM to user ID {user_id}."
    except Exception as e:
        return f"Error: {e}"

def send_dm_by_id(user_id: str, content: str):
    """Gửi một tin nhắn trực tiếp (DM) đến người dùng bằng ID Discord của họ.
    Hữu ích khi cần gửi thông tin riêng tư cho một người dùng cụ thể.

    Args:
        user_id (str): ID Discord duy nhất của người dùng cần gửi tin nhắn.
        content (str): Nội dung tin nhắn văn bản cần gửi.
    """
    try:
        future = asyncio.run_coroutine_threadsafe(_async_send_dm_by_id(user_id, content), client.loop)
        return future.result(timeout=10)
    except Exception as e:
        return f"Error: {e}"

async def _async_send_message_to_channel_by_id(channel_id: str, content: str):
    try:
        channel = client.get_channel(int(channel_id))
        if channel and isinstance(channel, discord.TextChannel):
            sent_message = await channel.send(content)
            return sent_message
    except Exception:
        return None

def send_message_to_channel_by_id(channel_id: str, content: str):
    """Gửi một tin nhắn văn bản đến một kênh Discord cụ thể bằng ID của kênh."""
    try:
        future = asyncio.run_coroutine_threadsafe(_async_send_message_to_channel_by_id(channel_id, content), client.loop)
        return future.result(timeout=10)
    except Exception as e:
        return f"Error: {e}"

async def _async_send_image_to_channel(channel_id: str, image_path_or_url: str, message: str = ""):
    try:
        channel = client.get_channel(int(channel_id))
        if not (channel and isinstance(channel, discord.TextChannel)):
            return f"Error: Could not find text channel with ID {channel_id}."
        file = None
        if image_path_or_url.startswith('http'):
            response = requests.get(image_path_or_url, stream=True, timeout=20)
            response.raise_for_status()
            filename = image_path_or_url.split('/')[-1] or "image.png"
            file = discord.File(io.BytesIO(response.content), filename=filename)
        else:
            file = discord.File(image_path_or_url)
        await channel.send(content=message, file=file)
        return f"Successfully sent image to channel ID {channel_id}."
    except Exception as e:
        return f"Error: {e}"

def send_image_to_channel(channel_id: str, image_path_or_url: str, message: str = ""):
    """Gửi một file ảnh đến một kênh Discord cụ thể bằng ID của kênh."""
    try:
        future = asyncio.run_coroutine_threadsafe(_async_send_image_to_channel(channel_id, image_path_or_url, message), client.loop)
        return future.result(timeout=30)
    except Exception as e:
        return f"Error: {e}"

async def _async_create_text_channel(guild_id: str, channel_name: str, category_name: str = None):
    try:
        guild = client.get_guild(int(guild_id))
        if not guild:
            return f"Error: Could not find server with ID {guild_id}."
        category = discord.utils.get(guild.categories, name=category_name) if category_name else None
        new_channel = await guild.create_text_channel(name=channel_name.lower().replace(' ', '-'), category=category)
        return f"Successfully created new text channel '#{new_channel.name}' with ID {new_channel.id}."
    except Exception as e:
        return f"Error: {e}"

def create_text_channel(guild_id: str, channel_name: str, category_name: str = None):
    """Tạo một kênh văn bản mới trên một server (guild) Discord."""
    try:
        future = asyncio.run_coroutine_threadsafe(_async_create_text_channel(guild_id, channel_name, category_name), client.loop)
        return future.result(timeout=10)
    except Exception as e:
        return f"Error: {e}"

async def _async_create_role(guild_id: str, role_name: str, color_hex: str = None):
    try:
        guild = client.get_guild(int(guild_id))
        if not guild:
            return f"Error: Could not find server with ID {guild_id}."
        color = discord.Color(int(color_hex.lstrip('#'), 16)) if color_hex else discord.Color.default()
        new_role = await guild.create_role(name=role_name, color=color, reason="Created by TOR AI")
        return f"Successfully created new role '@{new_role.name}' with ID {new_role.id}."
    except Exception as e:
        return f"Error: {e}"

def create_role(guild_id: str, role_name: str, color_hex: str = None):
    """Tạo một role mới trên một server Discord cụ thể."""
    try:
        future = asyncio.run_coroutine_threadsafe(_async_create_role(guild_id, role_name, color_hex), client.loop)
        return future.result(timeout=10)
    except Exception as e:
        return f"Error: {e}"

async def _async_create_webhook(channel_id: str, name: str):
    try:
        channel = client.get_channel(int(channel_id))
        if not (channel and isinstance(channel, discord.TextChannel)):
            return f"Error: Could not find text channel with ID {channel_id}."
        webhook = await channel.create_webhook(name=name, reason="Created by TOR AI")
        return f"Successfully created a new webhook named '{webhook.name}'. The URL is: {webhook.url}"
    except Exception as e:
        return f"Error: {e}"

def create_webhook(channel_id: str, name: str):
    """Tạo một webhook mới cho một kênh văn bản cụ thể."""
    try:
        future = asyncio.run_coroutine_threadsafe(_async_create_webhook(channel_id, name), client.loop)
        return future.result(timeout=10)
    except Exception as e:
        return f"Error: {e}"

def _sync_generate_image(prompt: str):
    if not HUGGING_FACE_API_TOKEN:
        return "Error: Hugging Face API Token is not configured."
    headers = {"Authorization": f"Bearer {HUGGING_FACE_API_TOKEN}"}
    payload = {"inputs": prompt}
    API_URL = "https://api-inference.huggingface.co/models/stabilityai/stable-diffusion-xl-base-1.0"
    try:
        response = requests.post(API_URL, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        timestamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        image_filename = f"generated_image_{timestamp}.png"
        uploads_dir = os.path.join(BASE_DIR, 'uploads')
        os.makedirs(uploads_dir, exist_ok=True)
        image_path = os.path.join(uploads_dir, image_filename)
        with open(image_path, "wb") as f:
            f.write(response.content)
        return image_path
    except Exception as e:
        return f"Error: {e}"

def generate_image(prompt: str, channel_id: str):
    """Tạo ra một hình ảnh dựa trên mô tả của người dùng và gửi nó vào một kênh cụ thể."""
    image_path = _sync_generate_image(prompt)
    if image_path.startswith("Error:"):
        return image_path
    message_to_send = f"Đây là ảnh bạn yêu cầu: `{prompt}`"
    future = asyncio.run_coroutine_threadsafe(_async_send_image_to_channel(channel_id, image_path, message_to_send), client.loop)
    try:
        result = future.result(timeout=30)
        if os.path.exists(image_path):
            os.remove(image_path)
        return f"Đã tạo và gửi ảnh thành công."
    except Exception as e:
        return f"Error: {e}"

def perform_web_search(query: str):
    """Tìm kiếm thông tin trên Google, sau đó đọc và tóm tắt nội dung của kết quả hàng đầu."""
    try:
        from googlesearch import search
        search_results = list(search(query, tld="com", lang="vi", num=5, stop=5, pause=2.0))
        if not search_results:
            return "Không tìm thấy kết quả nào."
        top_url = search_results[0]
        response = requests.get(top_url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')
        for script in soup(["script", "style"]):
            script.decompose()
        text = '\n'.join(line.strip() for line in soup.get_text().splitlines() if line.strip())
        summary = text[:2500] + "..." if len(text) > 2500 else text
        return f"Tóm tắt từ {top_url}:\n{summary}"
    except Exception as e:
        return f"Lỗi khi tìm kiếm: {e}"

async def _async_delete_bot_last_message(channel_id: str):
    if int(channel_id) in last_bot_messages:
        message_to_delete = last_bot_messages.pop(int(channel_id))
        try:
            await message_to_delete.delete()
            return "Đã xóa tin nhắn cuối cùng của tôi."
        except Exception as e:
            return f"Lỗi: {e}"
    return "Không có tin nhắn nào của tôi để xóa."

def delete_bot_last_message(channel_id: str):
    """Xóa tin nhắn trả lời cuối cùng của chính bot trong một kênh."""
    try:
        future = asyncio.run_coroutine_threadsafe(_async_delete_bot_last_message(channel_id), client.loop)
        return future.result(timeout=10)
    except Exception as e:
        return f"Lỗi: {e}"

async def _async_delete_specific_message(channel_id: str, message_id: str):
    try:
        channel = client.get_channel(int(channel_id))
        message = await channel.fetch_message(int(message_id))
        await message.delete()
        return f"Đã xóa tin nhắn ID {message_id}."
    except Exception as e:
        return f"Lỗi: {e}"

def delete_specific_message(channel_id: str, message_id: str):
    """Xóa một tin nhắn cụ thể dựa trên ID của nó."""
    try:
        future = asyncio.run_coroutine_threadsafe(_async_delete_specific_message(channel_id, message_id), client.loop)
        return future.result(timeout=10)
    except Exception as e:
        return f"Lỗi: {e}"

async def _async_purge_messages(channel_id: str, amount: int, author_id: str):
    if str(author_id) != ADMIN_USER_ID:
        return "Lỗi: Chỉ admin mới có quyền."
    channel = client.get_channel(int(channel_id))
    deleted = await channel.purge(limit=int(amount))
    return f"Đã xóa {len(deleted)} tin nhắn."

def purge_messages(channel_id: str, amount: int, author_id: str):
    """(Admin-only) Xóa nhiều tin nhắn trong một kênh."""
    try:
        future = asyncio.run_coroutine_threadsafe(_async_purge_messages(channel_id, amount, author_id), client.loop)
        return future.result(timeout=20)
    except Exception as e:
        return f"Lỗi: {e}"

def create_model():
    tools = [perform_web_search, send_discord_message, send_dm_by_id, send_message_to_channel_by_id, send_image_to_channel, create_text_channel, create_role, create_webhook, generate_image, delete_bot_last_message, delete_specific_message, purge_messages]
    return genai.GenerativeModel('gemini-1.5-flash-latest', tools=tools)

try:
    if not GEMINI_API_KEYS:
        raise ValueError("GEMINI_API_KEYS not found in .env file.")
    genai.configure(api_key=GEMINI_API_KEYS[current_key_index])
    MODEL = create_model()
except Exception as e:
    print(f"!!! Error configuring Gemini API: {e}")

async def send_with_key_rotation(user_channel_key, prompt_parts, thinking_message):
    global MODEL, current_key_index
    chat = chat_sessions.get(user_channel_key)
    if not chat:
        chat = MODEL.start_chat(enable_automatic_function_calling=True)
        chat_sessions[user_channel_key] = chat
    for i in range(len(GEMINI_API_KEYS)):
        try:
            response = await chat.send_message_async(prompt_parts)
            return response
        except Exception as e:
            if "429" in str(e) and "quota" in str(e).lower():
                print(f"--- Quota exceeded for key index {current_key_index}. Rotating key. ---")
                current_key_index = (current_key_index + 1) % len(GEMINI_API_KEYS)
                print(f"--- Switching to key index {current_key_index}. ---")
                genai.configure(api_key=GEMINI_API_KEYS[current_key_index])
                MODEL = create_model()
                chat = MODEL.start_chat(enable_automatic_function_calling=True)
                chat_sessions[user_channel_key] = chat
                if i < len(GEMINI_API_KEYS) - 1:
                    if thinking_message:
                        try:
                            await thinking_message.edit(content=f"Key hiện tại đã hết hạn mức, đang thử lại với key khác...")
                        except discord.NotFound:
                            pass
                    continue
                else:
                    raise Exception("Tất cả các API key của Gemini đều đã hết hạn mức.")
            else:
                raise e
    raise Exception("Không thể nhận phản hồi từ Gemini sau khi đã thử tất cả các key.")

def log_conversation(user_id, user_message, bot_response):
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        log_file_path = os.path.join(LOG_DIR, f"{user_id}.log")
        with open(log_file_path, "a", encoding="utf-8") as f:
            timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            sanitized_user_message = user_message.replace('\n', '\\n')
            sanitized_bot_response = bot_response.replace('\n', '\\n')
            f.write(f"[{timestamp}] User: {sanitized_user_message}\n")
            f.write(f"[{timestamp}] Bot: {sanitized_bot_response}\n\n")
    except Exception as e:
        print(f"!!! Failed to log conversation for user {user_id}: {e}")

def load_seen_users():
    try:
        with open(SEEN_USERS_FILE, 'r') as f:
            return set(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()

def add_seen_user(user_id):
    seen_users = load_seen_users()
    seen_users.add(user_id)
    with open(SEEN_USERS_FILE, 'w') as f:
        json.dump(list(seen_users), f)

def load_terms_text():
    try:
        with open(TERMS_FILE, 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return "Nội quy chưa được thiết lập. Vui lòng liên hệ admin."
    except Exception as e:
        return "Lỗi khi đọc nội quy. Vui lòng thử lại sau."

async def send_rules_dm(member):
    print(f"First time user: {member.name}. Sending them the rules.")
    terms_content = load_terms_text()
    if "Lỗi" in terms_content or "chưa được thiết lập" in terms_content:
        await member.send("Rất tiếc, không thể gửi nội quy lúc này. Vui lòng liên hệ admin.")
        return
    try:
        welcome_embed = discord.Embed(title=f"Chào mừng {member.display_name}!", description="Mình là TOR. Trước khi bắt đầu, bạn hãy đọc qua nội quy và quy tắc sử dụng AI nhé.", color=discord.Color.green())
        await member.send(embed=welcome_embed)
        parts = terms_content.split("\n---\n")
        for part in parts:
            if part.strip():
                await member.send(part)
        print(f"Successfully sent rules to {member.name}")
        add_seen_user(member.id)
    except discord.errors.Forbidden:
        print(f"Could not send DM to {member.name}. They may have DMs disabled.")
    except Exception as e:
        print(f"An error occurred while sending rules to new member: {e}")

async def get_prompt_parts(message):
    prompt_parts = []
    text_content = message.content.replace(f'<@!{client.user.id}>', '').strip()
    context_for_ai = f"[Bối cảnh: Người dùng '{message.author.name}' (ID: {message.author.id}), Kênh ID: '{message.channel.id}'"
    if message.reference and message.reference.message_id:
        context_for_ai += f", Trả lời tin nhắn ID: '{message.reference.message_id}'"
    context_for_ai += f", Nội dung tin nhắn gốc: '{message.content}']\n"
    urls = re.findall(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', text_content)
    if urls:
        url_message = await message.channel.send(f"Đang truy cập {len(urls)} link để lấy nội dung...")
        web_content_prompt = ""
        try:
            for url in urls:
                try:
                    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'}
                    response = requests.get(url, timeout=20, headers=headers, allow_redirects=True)
                    response.raise_for_status()
                    if 'text/html' in response.headers.get('Content-Type', ''):
                        soup = BeautifulSoup(response.text, 'html.parser')
                        for script_or_style in soup(["script", "style"]):
                            script_or_style.decompose()
                        clean_text = '\n'.join(line for line in soup.get_text().splitlines() if line.strip())
                        if clean_text:
                            web_content_prompt += f"--- Start of content from {url} ---\n{clean_text[:8000]}\n--- End of content from {url}---\n\n"
                    text_content = text_content.replace(url, '')
                except requests.exceptions.RequestException as e:
                    await message.channel.send(f"Xin lỗi, tôi không thể truy cập được link: {url} (Lỗi: {e}).")
            await url_message.delete()
            if web_content_prompt:
                prompt_parts.append("Dưới đây là nội dung tôi đã đọc từ các link bạn cung cấp:\n" + web_content_prompt)
        except discord.errors.NotFound:
            pass
    if text_content.strip():
        prompt_parts.append(context_for_ai + text_content)
    for attachment in message.attachments:
        if attachment.content_type and attachment.content_type.startswith('image/'):
            if attachment.size > 8 * 1024 * 1024:
                await message.channel.send("Rất tiếc, hình ảnh này quá lớn (tối đa 8MB).")
                return None
            try:
                image_bytes = await attachment.read()
                img = Image.open(io.BytesIO(image_bytes))
                prompt_parts.append(img)
            except Exception as e:
                await message.channel.send("Rất tiếc, tôi không thể xử lý hình ảnh đó.")
                return None
    if not prompt_parts:
        return None
    has_text = any(isinstance(p, str) and p.strip() for p in prompt_parts)
    if not has_text and any(isinstance(p, Image.Image) for p in prompt_parts):
        prompt_parts.insert(0, "Hãy mô tả (các) hình ảnh sau đây một cách chi tiết.")
    return prompt_parts

# --- Discord Client Setup ---

class MyClient(discord.Client):
    def __init__(self, *, intents: discord.Intents):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        report_menu = app_commands.ContextMenu(
            name='Báo cáo Tin Nhắn',
            callback=report_message_context_menu,
        )
        self.tree.add_command(report_menu)
        await self.tree.sync()
        print("Command tree synced.")

    async def on_ready(self):
        print(f'Logged in as {self.user} (ID: {self.user.id})')
        try:
            activity = discord.Game(name="Đang trò chuyện cùng mọi người")
            await self.change_presence(status=discord.Status.online, activity=activity)
            print("Bot activity status has been set.")
        except Exception as e:
            print(f"Error setting bot status: {e}")

intents = discord.Intents.default()
intents.messages = True
intents.message_content = True
client = MyClient(intents=intents)

# --- App Commands (Context Menus) ---

async def report_message_context_menu(interaction: discord.Interaction, message: discord.Message):
    if not ADMIN_CHANNEL_ID:
        return await interaction.response.send_message("Lỗi: Kênh admin chưa được cài đặt.", ephemeral=True)
    admin_channel = client.get_channel(int(ADMIN_CHANNEL_ID))
    if not admin_channel:
        return await interaction.response.send_message("Lỗi: Không tìm thấy kênh admin.", ephemeral=True)
    embed = discord.Embed(title="Báo cáo Tin nhắn Mới", color=discord.Color.orange(), timestamp=datetime.datetime.utcnow())
    embed.add_field(name="Nội dung Báo cáo", value=f">>> {message.content}" if message.content else ">(Không có nội dung chữ)", inline=False)
    embed.add_field(name="Người gửi", value=message.author.mention, inline=True)
    embed.add_field(name="Người Báo cáo", value=interaction.user.mention, inline=True)
    embed.add_field(name="Kênh", value=message.channel.mention, inline=True)
    embed.add_field(name="Link tới Tin nhắn", value=f"[Nhấn vào đây]({message.jump_url})", inline=False)
    embed.set_thumbnail(url=message.author.display_avatar.url)
    try:
        await admin_channel.send(embed=embed)
        await interaction.response.send_message(f"Cảm ơn bạn! Đã báo cáo tin nhắn của {message.author.mention} đến đội ngũ quản trị.", ephemeral=True)
    except Exception as e:
        await interaction.response.send_message(f"Lỗi khi gửi báo cáo: {e}", ephemeral=True)

# --- Event Handlers ---

@client.event
async def on_message(message):
    if message.author == client.user or MODEL is None or message.author.bot:
        return

    # Admin commands remain hardcoded
    if ADMIN_USER_ID and str(message.author.id) == ADMIN_USER_ID and message.content.startswith('!'):
        content_lower = message.content.lower()
        if any(keyword in content_lower for keyword in ["!lichsu", "!history", "xem log"]):
            target_user_id = next((part for part in message.content.split() if part.isdigit()), None)
            if not target_user_id:
                await message.channel.send("Vui lòng cung cấp ID người dùng (ví dụ: `xem lịch sử 123456789...")
                return
            log_file_path = os.path.join(LOG_DIR, f"{target_user_id}.log")
            if os.path.exists(log_file_path):
                try:
                    dm_channel = await message.author.create_dm()
                    with open(log_file_path, "rb") as f:
                        await dm_channel.send(f"Lịch sử trò chuyện của user ID: {target_user_id}", file=discord.File(f, filename=f"{target_user_id}_chat_history.log"))
                    await message.channel.send(f"Đã gửi lịch sử của user `{target_user_id}` qua DM.")
                except discord.errors.Forbidden:
                    await message.channel.send("Lỗi: Không thể gửi DM. Vui lòng kiểm tra cài đặt quyền riêng tư.")
                except Exception as e:
                    await message.channel.send(f"Lỗi khi gửi file log: {e}")
            else:
                await message.channel.send(f"Không tìm thấy lịch sử cho user ID: `{target_user_id}`")
            return

    # Natural language processing for all other interactions
    user_channel_key = (message.author.id, message.channel.id)
    is_mentioned = client.user.mentioned_in(message)
    is_continuing_chat = user_channel_key in chat_sessions

    if not is_mentioned and not is_continuing_chat:
        return

    if is_continuing_chat and message.content.strip().lower() in ['dừng', 'stop']:
        del chat_sessions[user_channel_key]
        await message.channel.send("TOR đã kết thúc cuộc trò chuyện. Hãy @mention TOR để bắt đầu lại.")
        return

    if not is_continuing_chat:
        if message.author.id not in load_seen_users():
            await send_rules_dm(message.author)
        await message.channel.send("Chào bạn, mình là TOR. Bạn cần mình giúp gì? (Gõ `dừng` để kết thúc)")

    prompt_parts = await get_prompt_parts(message)
    if not prompt_parts:
        return

    thinking_message = None
    try:
        thinking_message = await message.channel.send("TOR đang xử lý...")
        response = await send_with_key_rotation(user_channel_key, prompt_parts, thinking_message)
        response_text = response.text
        
        # Store the bot's response message to be deleted later if requested
        bot_message = await message.channel.send(response_text)
        last_bot_messages[message.channel.id] = bot_message
        
        await thinking_message.delete()
        thinking_message = None

        if response_text:
            log_conversation(message.author.id, message.content, response_text)

    except Exception as e:
        print(f"An error occurred during the agentic Gemini call: {e}")
        error_message = "Rất tiếc, TOR đã gặp lỗi trong quá trình xử lý."
        if "quota" in str(e).lower():
            error_message = "Tất cả các API key của Gemini đều đã hết hạn mức. Vui lòng thử lại sau."
        elif "The user has been blocked" in str(e):
             error_message = "Rất tiếc, TOR không thể phản hồi do nội dung của bạn có thể vi phạm chính sách an toàn."
        
        if thinking_message:
            await thinking_message.edit(content=error_message)
        else:
            await message.channel.send(error_message)
    finally:
        if thinking_message:
            try: await thinking_message.delete() 
            except: pass

# --- Main Execution ---

if __name__ == "__main__":
    if not DISCORD_TOKEN or not GEMINI_API_KEYS:
        print("Error: DISCORD_TOKEN or GEMINI_API_KEYS is not set in .env file.")
    elif MODEL is None:
        print("Error: Gemini Model could not be initialized. Bot will not start.")
    else:
        client.run(DISCORD_TOKEN)
