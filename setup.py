#!/usr/bin/env python3
"""
Live AI Agent Testing Framework - Setup Script
"""
from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

with open("requirements.txt", "r", encoding="utf-8") as fh:
    requirements = [line.strip() for line in fh if line.strip() and not line.startswith("#")]

setup(
    name="live-ai-agent-testing-framework",
    version="1.0.0",
    author="Yazanus94-dot",
    description="Professional AI Agent Testing Framework with live and mock execution",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/yazanus94-dot/live-ai-agent-testing-framework",
    project_urls={
        "Documentation": "https://github.com/yazanus94-dot/live-ai-agent-testing-framework/blob/main/README.md",
        "Bug Tracker": "https://github.com/yazanus94-dot/live-ai-agent-testing-framework/issues",
    },
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    python_requires=">=3.10,<4.0",
    install_requires=requirements,
    extras_require={
        "dev": [
            "ruff>=0.1.0",
            "mypy>=1.0.0",
            "pytest-cov>=4.0.0",
        ],
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Software Development :: Testing",
        "Topic :: Artificial Intelligence",
    ],
    entry_points={
        "console_scripts": [
            "agent-test=src.cli:main",
        ],
    },
)
