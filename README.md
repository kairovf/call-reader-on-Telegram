Crypto Signal Bot
Automated cryptocurrency trading bot that reads signals from Telegram channels, parses entry/exit parameters, and executes trades on Binance Futures with built-in risk management, position sizing, and real-time monitoring.
How It Works
Telegram Signal → Parse → Validate → Duplicate Guard → Slippage Check → Risk Sizing → Execute on Binance → Monitor → DB
The bot listens to a configured Telegram channel for trading signals (e.g., #BTC/USDT LONG Entry: 65000-65500 Stop Loss: 64000 Target: 67000), parses them into structured data, runs them through a multi-stage validation pipeline, and executes orders on Binance Futures via REST and WebSocket APIs.
Features

Signal Parsing — Regex-based parser supporting multiple signal formats (Portuguese and English), long/short detection, entry ranges, stop loss, and multiple take-profit targets
Execution Engine — Async order execution on Binance Futures with split entries (5 splits default), slippage control, and duplicate trade prevention
Risk Management — Configurable risk per trade, position sizing based on stop loss distance, leverage control, and 24h volume liquidity filtering
Position Management — Real-time position tracking, trailing stop, and automatic breakeven adjustment
Monitoring — Health checks for all components, partial fill detection, PnL tracking, and WebSocket price feed
Dashboard — Streamlit-based web dashboard for trade visualization and performance tracking
Database — PostgreSQL trade repository with full trade lifecycle logging
Docker — Full Docker Compose setup (bot + database + dashboard) for one-command deployment

Architecture
├── config/          # Centralized settings (all from env vars)
├── connectors/      # Binance REST, Binance WebSocket, Telegram Bot API
├── core/            # Event bus, logger
├── strategy/        # Signal parser, signal validator
├── execution/       # Async execution engine, order manager, duplicate guard, slippage control
├── risk/            # Position sizer, liquidity filter
├── portfolio/       # Position engine, position sync
├── features/        # Trailing stop manager, breakeven manager
├── monitoring/      # Health monitor, partial fill detector, PnL monitor, WebSocket price feed
├── database/        # PostgreSQL connection, trade repository
├── dashboard/       # Streamlit dashboard
├── infra/docker/    # Dockerfile, docker-compose.yml, init.sql, .env.example
└── main.py          # Entry point — launches all components
Tech Stack

Python 3.10+
Binance Futures API (REST + WebSocket)
Telegram Bot API (long-polling)
PostgreSQL (trade storage)
Streamlit (dashboard)
Docker & Docker Compose (deployment)
asyncio (concurrent WebSocket streams)
threading (Telegram listener + position engine)

Setup
1. Clone the repository
bashgit clone https://github.com/kairovf/crypto-signal-bot.git
cd crypto-signal-bot
2. Configure environment variables
bashcp infra/docker/.env.example infra/docker/.env
Edit infra/docker/.env and fill in your credentials:
TELEGRAM_TOKEN=your_telegram_bot_token
TELEGRAM_CHAT_ID=your_chat_id
BINANCE_API_KEY=your_binance_api_key
BINANCE_SECRET=your_binance_secret
3. Run with Docker (recommended)
bashcd infra/docker
docker-compose up -d
This starts:

PostgreSQL database (port 5432)
Trading bot (auto-connects to Telegram and Binance)
Streamlit dashboard (port 8501)

4. Run locally (alternative)
bashpip install -r requirements.txt

# Start PostgreSQL separately, then:
export TELEGRAM_TOKEN=your_token
export TELEGRAM_CHAT_ID=your_chat_id
export BINANCE_API_KEY=your_key
export BINANCE_SECRET=your_secret

python main.py
Configuration
All settings are loaded from environment variables with sensible defaults:
VariableDefaultDescriptionTELEGRAM_TOKEN—Telegram Bot API tokenTELEGRAM_CHAT_ID—Chat ID to listen for signalsBINANCE_API_KEY—Binance Futures API keyBINANCE_SECRET—Binance Futures API secretRISK_PER_TRADE0.01Risk 1% of account per tradeMAX_TRADES3Maximum concurrent open tradesLEVERAGE10Default leverageTRAILING_DISTANCE0.003Trailing stop distance (0.3%)MIN_VOLUME_24H50,000,000Minimum 24h volume filter
Signal Format
The parser supports signals in this format:
#BTC/USDT LONG
Entry: 65000 - 65500
Stop Loss: 64000
Target 1: 66000
Target 2: 67000
Target 3: 68000
Both English and Portuguese formats are supported (Entrada / Entry, Stop Loss).
Disclaimer
This software is for educational and research purposes only. Cryptocurrency trading involves substantial risk. Use at your own risk. The authors are not responsible for any financial losses incurred through the use of this software. Always test with small amounts or on testnet before using real funds.
