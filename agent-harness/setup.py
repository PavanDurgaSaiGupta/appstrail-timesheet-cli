#!/usr/bin/env python3
"""setup.py for cli-anything-appstrail."""

from setuptools import setup, find_namespace_packages

with open("cli_anything/appstrail/README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="cli-anything-appstrail",
    version="1.0.0",
    author="cli-anything contributors",
    description="CLI harness for Appstrail Team & Timesheets (https://timesheet.appstrail.in)",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/HKUDS/CLI-Anything",
    packages=find_namespace_packages(include=["cli_anything.*"]),
    python_requires=">=3.10",
    install_requires=[
        "click>=8.0.0",
        "prompt-toolkit>=3.0.0",
        "requests>=2.28.0",
        "mcp>=1.0.0",
        "fastapi>=0.115.0",
        "uvicorn>=0.30.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "httpx>=0.27.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "cli-anything-appstrail=cli_anything.appstrail.appstrail_cli:main",
            "cli-anything-appstrail-mcp=cli_anything.appstrail.mcp_server:main",
            "cli-anything-appstrail-api=cli_anything.appstrail.http_server:main",
        ],
    },
    package_data={
        "cli_anything.appstrail": ["skills/*.md"],
    },
    include_package_data=True,
    zip_safe=False,
)
