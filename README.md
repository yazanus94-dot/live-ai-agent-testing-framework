# 🤖 Live AI Agent Testing Framework

A professional-grade testing framework for evaluating AI agents using OpenAI-compatible APIs with mock agent support.

## Features

- ✅ **Live Agent Execution** - Real API calls to OpenAI or compatible providers
- ✅ **Mock Agent Mode** - Run tests offline without API keys
- ✅ **30+ Test Scenarios** - Comprehensive test coverage
- ✅ **Multi-step Workflow Testing** - Verify complex agent behaviors
- ✅ **Prompt Injection Detection** - Security evaluation
- ✅ **Regression & Baseline Comparison** - Track performance over time
- ✅ **JSON & HTML Reports** - Professional reporting
- ✅ **Latency & Token Tracking** - Performance metrics

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run all tests (mock mode by default)
pytest tests/

# Run with real API (set OPENAI_API_KEY in .env)
export OPENAI_API_KEY=your_key_here
pytest tests/ --live
```

## Architecture

```
live-ai-agent-testing-framework/
├── src/
│   ├── __init__.py
│   ├── agent_engine/
│   │   ├── __init__.py
│   │   ├── base.py          # Abstract agent interface
│   │   ├── openai_agent.py  # OpenAI API implementation
│   │   └── mock_agent.py    # Offline mock agent
│   ├── config.py            # Configuration management
│   └── tools/               # Tool registration & execution
├── tests/
│   ├── unit/                # Unit tests
│   └── integration/         # Integration tests
├── artifacts/               # Test reports
├── docs/                    # Documentation
├── .github/workflows/       # CI/CD pipelines
├── requirements.txt
├── setup.py
└── pytest.ini
```

## License

MIT License
