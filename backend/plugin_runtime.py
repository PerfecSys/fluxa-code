"""What a plugin's Python can import in the packaged editor.

PyInstaller bundles only the modules the app itself imports, and a plugin's code is
read at runtime — so the exe carries these on the plugins' behalf. Beyond them, a
plugin has the editor's own modules (routers.fs, spellcheck, config_store, wsl_utils),
FastAPI, Pydantic and whatever pure-Python code it brings in its own folder.
"""

# ruff: noqa: F401
import asyncio
import base64
import colorsys
import concurrent.futures
import contextlib
import copy
import csv
import dataclasses
import datetime
import decimal
import difflib
import glob
import hashlib
import html
import io
import itertools
import json
import lzma
import math
import mimetypes
import posixpath
import random
import shlex
import shutil
import signal
import socket
import sqlite3
import ssl
import string
import struct
import subprocess
import tempfile
import textwrap
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import uuid
import xml.dom.minidom
import xml.etree.ElementTree
import xml.sax.saxutils
import zipfile
import zlib

import httpx  # the LM Studio plugin: its server, OpenAI's chat API
import websockets.asyncio.client
import yaml

import pdf  # the editor's own: a page to PDF (pdf.py)
import prompt_files  # the editor's own: the assistants' prompts and skills as files (Claude Code, Codex)

# the Bancos plugin: Oracle (thin mode, no Oracle Client), PostgreSQL, MySQL/MariaDB, SQL
# Server (with TLS through pyOpenSSL and certifi's CAs), the passwords' cipher.
# python-oracledb imports these from its compiled thin_impl, where PyInstaller can't see them.
import cryptography.fernet
import cryptography.hazmat.primitives.asymmetric.padding
import cryptography.hazmat.primitives.asymmetric.rsa
import cryptography.hazmat.primitives.ciphers
import cryptography.hazmat.primitives.hashes
import cryptography.hazmat.primitives.hmac
import cryptography.hazmat.primitives.kdf.pbkdf2
import cryptography.hazmat.primitives.padding
import cryptography.hazmat.primitives.serialization
import cryptography.x509
import certifi
import OpenSSL.SSL
import oracledb
import pg8000.dbapi
import pymysql
import pymysql.cursors
import pytds
import pytds.tls

# the Relatórios plugin: Excel files with native charts
import openpyxl
import openpyxl.chart
import openpyxl.chart.label
import openpyxl.styles
import openpyxl.utils
import openpyxl.worksheet.properties
