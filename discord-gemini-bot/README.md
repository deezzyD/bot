# Discord Gemini Bot

This is a simple Discord bot that integrates with Google's Gemini API to answer questions when mentioned.

## Setup

### 1. Prerequisites

- Python 3.7+
- A Discord account and a server where you have administrative permissions.
- A Google account.

### 2. Get API Keys and Tokens

#### a) Discord Bot Token

1.  Go to the [Discord Developer Portal](https://discord.com/developers/applications).
2.  Click **"New Application"** and give it a name.
3.  Go to the **"Bot"** tab and click **"Add Bot"**.
4.  Under the bot's username, click **"Reset Token"** to reveal the token. Copy this token.
    *   **IMPORTANT:** Do not share this token with anyone.
5.  Enable the **"Message Content Intent"** under the "Privileged Gateway Intents" section on the same page.
6.  Go to the **"OAuth2 -> URL Generator"** tab.
7.  Select the `bot` scope.
8.  In the "Bot Permissions" section that appears, select `Send Messages` and `Read Message History`.
9.  Copy the generated URL at the bottom and paste it into your browser to invite the bot to your server.

#### b) Gemini API Key

1.  Go to [Google AI Studio](https://aistudio.google.com/).
2.  Sign in with your Google account.
3.  Click on **"Get API key"** in the top left corner.
4.  Click **"Create API key in new project"**.
5.  Copy the generated API key.

### 3. Configure Environment Variables

1.  In the same directory as the bot, you will find a file named `.env`.
2.  Open it and replace the placeholder values with your actual token and API key:

    ```
    DISCORD_TOKEN="YOUR_DISCORD_TOKEN_HERE"
    GEMINI_API_KEY="YOUR_GEMINI_API_KEY_HERE"
    ```

### 4. Run the Bot

1.  Open a terminal or command prompt.
2.  Navigate to the `discord-gemini-bot` directory:
    ```sh
    cd path\to\discord-gemini-bot
    ```
3.  Run the bot:
    ```sh
    python main.py
    ```

## Usage

Once the bot is running and has joined your server, you can interact with it by mentioning it followed by your question.

For example:
`@YourBotName what is the capital of France?`
