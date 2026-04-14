#!/usr/bin/env python3
"""
广告审核科普视频脚本 AI 生成器 v2.0
====================================
一键生成"审核官拆解违规案例"系列短视频脚本。

新特性（v2.0）：
  - 从腾讯文档在线表格自动读取历史脚本（通过 MCP）
  - 生成结果自动写回腾讯文档新 Sheet（通过 MCP）
  - 5 种剧情模式 + 头脑风暴模式
  - 本地 scripts/ 目录作为备用数据源

使用方式:
    python3 generate.py --industry 游戏 --topic "版权侵权与虚假宣传"
    python3 generate.py --industry 美妆 --topic "夸大功效" --mode theater
    python3 generate.py --brainstorm --industry 游戏
    python3 generate.py --interactive
"""

import os
import sys
import json
import argparse
import re
from datetime import datetime
from pathlib import Path

# ============================================================
# 配置
# ============================================================

SCRIPT_DIR = Path(__file__).parent
SCRIPTS_DIR = SCRIPT_DIR / "scripts"
TEMPLATES_DIR = SCRIPT_DIR / "templates"
DRAFTS_DIR = SCRIPT_DIR / "drafts"
CONFIG_FILE = SCRIPT_DIR / "config.json"

# 腾讯文档配置
TENCENT_DOC_FILE_ID = "DTnBzTkpyaEtZZnd2"
TENCENT_DOC_URL = f"https://docs.qq.com/sheet/{TENCENT_DOC_FILE_ID}"

# 默认配置
DEFAULT_CONFIG = {
    "llm_provider": "openai",
    "model": "gpt-4o",
    "api_key": "",
    "api_base": "",
    "temperature": 0.7,
    "max_tokens": 8000,
    "tencent_doc_file_id": TENCENT_DOC_FILE_ID,
}

# 行业与历史脚本的映射（本地 + 在线）
INDUSTRY_SCRIPTS = {
    "游戏": {"local": ["游戏1.md", "游戏2.md"], "sheets": ["游戏1", "游戏2"]},
    "通用": {"local": ["通用1.md", "通用2.md"], "sheets": ["通用1", "通用2"]},
    "食品": {"local": ["食品1.md"], "sheets": ["食品1"]},
    "美妆": {"local": ["美妆.md"], "sheets": ["美妆"]},
    "教育": {"local": ["教育.md"], "sheets": ["教育"]},
}

# 剧情模式定义
DRAMA_MODES = {
    "classic": {
        "name": "经典模式",
        "short": "优化师踩坑 → 审核官拆解",
        "description": (
            "这是最经典的叙事模式：\n"
            "1. 开场：行业优化师带着问题/素材找到审核官\n"
            "2. 案例拆解：审核官逐一拆解每个违规案例，优化师有真实反应\n"
            "3. 恍然大悟：优化师总结收获，承诺改正\n"
            "4. CTA：审核官呼吁关注\n"
            "5. 避坑清单：快速闪过要点字幕\n\n"
            "特点：结构清晰、角色互动强、信息传递高效。适合 3-5 个违规案例。"
        ),
    },
    "theater": {
        "name": "小剧场模式",
        "short": "独立小剧场轮播",
        "description": (
            "每个违规案例以独立'小剧场'形式呈现：\n"
            "1. 播放违规素材：直接展示违规广告内容\n"
            "2. 审核官弹窗/画外讲解：指出违规点\n"
            "3. 简短反应：优化师简短回应\n"
            "4. 切到下一个小剧场\n\n"
            "特点：节奏快、信息密度大、适合 4-6 个短小案例。"
        ),
    },
    "investigation": {
        "name": "暗访调查模式",
        "short": "审核官暗访优化师日常",
        "description": (
            "审核官以'暗访记者'身份潜入优化师工作环境：\n"
            "1. 潜入：审核官伪装，悄悄来到优化师工位\n"
            "2. 观察：偷看优化师正在制作的广告素材\n"
            "3. 抓包：发现违规后亮明身份，拆解违规点\n"
            "4. 教育：优化师从震惊到认同\n"
            "5. 转场：去下一个工位'暗访'\n\n"
            "特点：有悬念感、喜剧效果强、适合 3-4 个案例。"
        ),
    },
    "sitcom": {
        "name": "情景喜剧模式",
        "short": "审核办公室日常",
        "description": (
            "以审核办公室/窗口为场景，多个优化师轮番上场：\n"
            "1. 场景设定：审核官坐在窗口前，门口排着队\n"
            "2. 叫号：每个优化师带着不同违规素材上前\n"
            "3. 审核：审核官拆解违规点\n"
            "4. 下一位：优化师带着修改建议离开\n"
            "5. 最后一位：最后一个素材意外通过，反转\n\n"
            "特点：有节奏感、可容纳 4-6 个案例、轻松幽默风格。"
        ),
    },
    "free": {
        "name": "自由模式",
        "short": "用户自定义叙事结构",
        "description": (
            "用户自由描述想要的叙事风格。AI 在保持以下核心要素的前提下适配用户创意：\n\n"
            "必须保留：违规案例拆解 + CTA 呼吁 + 避坑清单\n"
            "可自定义：角色设定、叙事风格、场景设定、节奏和时长"
        ),
    },
}


# ============================================================
# 工具函数
# ============================================================

def load_config():
    """加载配置文件，不存在则创建默认配置"""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            config = json.load(f)
        for key, val in DEFAULT_CONFIG.items():
            if key not in config:
                config[key] = val
        return config
    else:
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG.copy()


def save_config(config):
    """保存配置文件"""
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def load_historical_scripts_local(industry: str, max_examples: int = 4) -> str:
    """
    从本地 scripts/ 目录加载历史脚本作为 few-shot 示例（备用方案）。
    优先加载与目标行业相同的脚本，再补充其他行业的脚本。
    """
    selected_files = []

    if industry in INDUSTRY_SCRIPTS:
        for fname in INDUSTRY_SCRIPTS[industry]["local"]:
            fpath = SCRIPTS_DIR / fname
            if fpath.exists():
                selected_files.append(fpath)

    all_scripts = sorted(SCRIPTS_DIR.glob("*.md"))
    for fpath in all_scripts:
        if fpath not in selected_files and len(selected_files) < max_examples:
            selected_files.append(fpath)

    examples = []
    for fpath in selected_files[:max_examples]:
        with open(fpath, "r", encoding="utf-8") as f:
            content = f.read()
        examples.append(f"---\n### 参考脚本：{fpath.stem}\n\n{content}")

    return "\n\n".join(examples)


def load_historical_scripts_online(industry: str, doc_content: str, max_examples: int = 4) -> str:
    """
    从腾讯文档读取的内容中提取历史脚本作为 few-shot 示例。
    doc_content 是通过 MCP get_content 获取的全部内容文本。
    """
    if not doc_content:
        print("⚠️  腾讯文档内容为空，回退到本地脚本")
        return load_historical_scripts_local(industry, max_examples)

    # 按 Sheet 分割内容
    sheets = parse_doc_content_to_sheets(doc_content)

    selected = []

    # 1. 优先加载目标行业的 Sheet
    if industry in INDUSTRY_SCRIPTS:
        for sheet_name in INDUSTRY_SCRIPTS[industry].get("sheets", []):
            if sheet_name in sheets:
                selected.append((sheet_name, sheets[sheet_name]))

    # 2. 补充其他行业
    for sheet_name, content in sheets.items():
        if len(selected) >= max_examples:
            break
        if not any(s[0] == sheet_name for s in selected):
            selected.append((sheet_name, content))

    # 3. 格式化
    examples = []
    for name, content in selected[:max_examples]:
        examples.append(f"---\n### 参考脚本：{name}\n\n{content}")

    return "\n\n".join(examples)


def parse_doc_content_to_sheets(doc_content: str) -> dict:
    """
    将腾讯文档的 get_content 返回的文本内容解析为 {sheet_name: content} 字典。
    腾讯文档返回格式通常是按 sheet 名分段的。
    """
    sheets = {}
    current_sheet = None
    current_lines = []

    for line in doc_content.split("\n"):
        # 匹配 Sheet 标识（腾讯文档返回格式中的 sheet 名）
        # 常见格式: "Sheet: xxx" 或 "---xxx---" 或直接以 sheet 名开头
        sheet_match = re.match(r"^(?:Sheet:\s*|---\s*)?([美妆食品游戏教育通用]\S*?)(?:\s*---)?$", line.strip())
        if sheet_match:
            if current_sheet and current_lines:
                sheets[current_sheet] = "\n".join(current_lines)
            current_sheet = sheet_match.group(1)
            current_lines = []
        elif current_sheet:
            current_lines.append(line)

    if current_sheet and current_lines:
        sheets[current_sheet] = "\n".join(current_lines)

    # 如果解析不出来（格式变了），直接把全部内容作为一个整体
    if not sheets:
        sheets["全部内容"] = doc_content

    return sheets


def get_mode_info(mode_key: str) -> dict:
    """获取剧情模式信息"""
    if mode_key not in DRAMA_MODES:
        print(f"⚠️  未知剧情模式 '{mode_key}'，使用默认经典模式")
        mode_key = "classic"
    return DRAMA_MODES[mode_key]


def load_prompt_template() -> str:
    """加载 Prompt 模板"""
    template_path = TEMPLATES_DIR / "prompt.md"
    with open(template_path, "r", encoding="utf-8") as f:
        return f.read()


def load_brainstorm_template() -> str:
    """加载头脑风暴 Prompt 模板"""
    template_path = TEMPLATES_DIR / "brainstorm.md"
    with open(template_path, "r", encoding="utf-8") as f:
        return f.read()


def build_prompt(
    industry: str,
    topic: str,
    mode: str = "classic",
    violation_cases: str = "",
    target_duration: int = 90,
    extra_requirements: str = "",
    examples: str = "",
) -> str:
    """构建完整的 Prompt

    Args:
        industry: 行业类型
        topic: 违规主题
        mode: 剧情模式
        violation_cases: 用户提供的具体违规案例（必填，禁止自行编造）
        target_duration: 目标时长（秒），由用户指定
        extra_requirements: 补充要求
        examples: 历史脚本参考（仅供风格参考）
    """
    template = load_prompt_template()
    mode_info = get_mode_info(mode)

    prompt = template.replace("{industry}", industry)
    prompt = prompt.replace("{topic}", topic)
    prompt = prompt.replace("{mode_name}", mode_info["name"])
    prompt = prompt.replace("{mode_description}", mode_info["description"])
    prompt = prompt.replace("{target_duration}", str(target_duration))
    prompt = prompt.replace("{violation_cases}", violation_cases or "【错误：未提供违规案例。请先向用户确认具体的违规案例后再生成脚本。禁止自行编造。】")
    prompt = prompt.replace("{extra_requirements}", extra_requirements or "无")
    prompt = prompt.replace("{examples}", examples)

    return prompt


def build_brainstorm_prompt(
    existing_topics: str,
    industry_filter: str = "所有行业",
    preference: str = "无特殊偏好",
    suggestion_count: int = 8,
) -> str:
    """构建头脑风暴 Prompt"""
    template = load_brainstorm_template()

    prompt = template.replace("{existing_topics}", existing_topics)
    prompt = prompt.replace("{industry_filter}", industry_filter)
    prompt = prompt.replace("{preference}", preference)
    prompt = prompt.replace("{suggestion_count}", str(suggestion_count))
    # 替换输出格式中的 {n} 占位符
    prompt = prompt.replace("{n}", "N")

    return prompt


# ============================================================
# LLM 调用
# ============================================================

def call_openai(prompt: str, config: dict) -> str:
    """调用 OpenAI / 兼容接口"""
    try:
        import openai
    except ImportError:
        print("❌ 请先安装 openai: pip3 install openai")
        sys.exit(1)

    client = openai.OpenAI(
        api_key=config["api_key"],
        base_url=config.get("api_base") or None,
    )

    response = client.chat.completions.create(
        model=config["model"],
        messages=[{"role": "user", "content": prompt}],
        temperature=config.get("temperature", 0.7),
        max_tokens=config.get("max_tokens", 8000),
    )
    return response.choices[0].message.content


def call_claude(prompt: str, config: dict) -> str:
    """调用 Claude API"""
    try:
        import anthropic
    except ImportError:
        print("❌ 请先安装 anthropic: pip3 install anthropic")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=config["api_key"])
    response = client.messages.create(
        model=config["model"],
        max_tokens=config.get("max_tokens", 8000),
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text


def call_llm(prompt: str, config: dict) -> str:
    """根据配置选择 LLM 提供商"""
    provider = config.get("llm_provider", "openai")

    if provider in ("openai", "deepseek", "hunyuan"):
        return call_openai(prompt, config)
    elif provider == "claude":
        return call_claude(prompt, config)
    else:
        return call_openai(prompt, config)


# ============================================================
# 脚本生成核心流程
# ============================================================

def generate_script(
    industry: str,
    topic: str,
    mode: str = "classic",
    violation_cases: str = "",
    target_duration: int = 90,
    extra_requirements: str = "",
    config: dict = None,
    doc_content: str = None,
) -> str:
    """
    生成视频脚本的核心函数。

    Args:
        industry: 行业类型
        topic: 违规主题
        mode: 剧情模式 (classic/theater/investigation/sitcom/free)
        violation_cases: 用户提供的具体违规案例（必填，禁止自行编造）
        target_duration: 目标时长（秒），由用户指定
        extra_requirements: 补充要求（可选）
        config: LLM 配置
        doc_content: 腾讯文档内容（可选，为空则使用本地脚本）

    Returns:
        生成的脚本文本（Markdown 格式）
    """
    if not violation_cases:
        print("❌ 错误：未提供违规案例。请先向用户确认具体的违规案例后再生成脚本。")
        print("   本 Skill 禁止自行编造违规案例。")
        return ""

    if config is None:
        config = load_config()

    mode_info = get_mode_info(mode)

    print(f"\n🎬 开始生成脚本...")
    print(f"   行业: {industry}")
    print(f"   主题: {topic}")
    print(f"   模式: {mode_info['name']}（{mode_info['short']}）")
    print(f"   目标时长: {target_duration}秒")
    print()

    # 1. 加载历史脚本
    print("📚 正在加载历史脚本...")
    if doc_content:
        examples = load_historical_scripts_online(industry, doc_content)
        print("   ✅ 从腾讯文档加载历史脚本")
    else:
        examples = load_historical_scripts_local(industry)
        print("   📁 从本地 scripts/ 加载历史脚本")

    # 2. 构建 Prompt
    print("📝 正在构建 Prompt...")
    prompt = build_prompt(
        industry, topic, mode,
        violation_cases, target_duration,
        extra_requirements, examples
    )
    print(f"   Prompt 长度: {len(prompt)} 字符")

    # 3. 调用 LLM
    print(f"🤖 正在调用 {config.get('llm_provider', 'openai')} ({config.get('model', 'gpt-4o')})...")
    result = call_llm(prompt, config)
    print(f"   ✅ 生成完成! 脚本长度: {len(result)} 字符")

    # 4. 保存本地草稿
    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_topic = topic.replace("/", "_").replace(" ", "_")[:20]
    draft_filename = f"{industry}_{safe_topic}_{timestamp}.md"
    draft_path = DRAFTS_DIR / draft_filename

    with open(draft_path, "w", encoding="utf-8") as f:
        f.write(result)

    print(f"\n✅ 本地草稿已保存: {draft_path}")

    return result


def generate_prompt_only(
    industry: str,
    topic: str,
    mode: str = "classic",
    violation_cases: str = "",
    target_duration: int = 90,
    extra_requirements: str = "",
    doc_content: str = None,
) -> str:
    """仅生成 Prompt（不调用 LLM）"""
    if not violation_cases:
        print("❌ 错误：未提供违规案例。请先向用户确认具体的违规案例后再生成脚本。")
        return ""

    if doc_content:
        examples = load_historical_scripts_online(industry, doc_content)
    else:
        examples = load_historical_scripts_local(industry)

    prompt = build_prompt(
        industry, topic, mode,
        violation_cases, target_duration,
        extra_requirements, examples
    )

    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_topic = topic.replace("/", "_").replace(" ", "_")[:20]
    prompt_path = DRAFTS_DIR / f"prompt_{industry}_{safe_topic}_{timestamp}.md"

    with open(prompt_path, "w", encoding="utf-8") as f:
        f.write(prompt)

    print(f"\n✅ Prompt 已保存到: {prompt_path}")
    print(f"📋 你可以复制内容到任何 AI 平台使用")
    print(f"   Prompt 长度: {len(prompt)} 字符")

    return prompt


def brainstorm(
    industry_filter: str = "所有行业",
    preference: str = "",
    suggestion_count: int = 8,
    doc_content: str = None,
    config: dict = None,
) -> str:
    """头脑风暴模式 — 生成选题建议"""
    if config is None:
        config = load_config()

    print(f"\n🧠 头脑风暴模式启动...")
    print(f"   目标行业: {industry_filter}")
    print(f"   建议数量: {suggestion_count}")
    print()

    # 1. 整理已有主题
    existing_topics = _summarize_existing_topics(doc_content)

    # 2. 构建 Prompt
    prompt = build_brainstorm_prompt(
        existing_topics, industry_filter,
        preference or "无特殊偏好", suggestion_count
    )

    # 3. 调用 LLM
    print(f"🤖 正在生成选题建议...")
    result = call_llm(prompt, config)

    # 4. 保存
    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = DRAFTS_DIR / f"brainstorm_{industry_filter}_{timestamp}.md"
    with open(path, "w", encoding="utf-8") as f:
        f.write(result)

    print(f"\n✅ 选题建议已保存: {path}")
    return result


def _summarize_existing_topics(doc_content: str = None) -> str:
    """整理已有脚本的主题列表"""
    topics = []

    # 从本地脚本读取
    for industry, info in INDUSTRY_SCRIPTS.items():
        for fname in info["local"]:
            fpath = SCRIPTS_DIR / fname
            if fpath.exists():
                with open(fpath, "r", encoding="utf-8") as f:
                    first_lines = f.read(500)
                # 提取脚本简介
                if "脚本简介" in first_lines:
                    intro = first_lines.split("脚本简介")[1].split("\n")[0].strip(": ：")
                    topics.append(f"- **{industry}/{fpath.stem}**：{intro[:100]}")
                else:
                    topics.append(f"- **{industry}/{fpath.stem}**")

    if not topics:
        return "暂无历史脚本"
    return "\n".join(topics)


# ============================================================
# 交互模式
# ============================================================

def interactive_mode():
    """交互式引导生成脚本"""
    print("=" * 60)
    print("🎬 广告审核科普视频脚本 AI 生成器 v2.0")
    print("=" * 60)
    print()

    # 0. 选择功能
    print("📌 请选择功能:")
    print("   1. 生成脚本")
    print("   2. 头脑风暴（找选题灵感）")
    print()
    func = input("请选择 [1/2，默认1]: ").strip() or "1"

    if func == "2":
        _interactive_brainstorm()
        return

    # 1. 选择行业
    industries = list(INDUSTRY_SCRIPTS.keys())
    print("\n📌 可选行业（已有历史脚本参考）:")
    for i, ind in enumerate(industries, 1):
        info = INDUSTRY_SCRIPTS[ind]
        print(f"   {i}. {ind} ({len(info['local'])} 个参考脚本)")
    print(f"   {len(industries) + 1}. 其他（自定义行业）")
    print()

    choice = input("请选择行业 [输入编号或行业名]: ").strip()
    if choice.isdigit():
        idx = int(choice) - 1
        if 0 <= idx < len(industries):
            industry = industries[idx]
        else:
            industry = input("请输入自定义行业名称: ").strip()
    else:
        industry = choice

    # 2. 输入违规主题
    topic = input("\n📌 请输入违规主题/方向: ").strip()
    if not topic:
        print("❌ 违规主题不能为空")
        sys.exit(1)

    # 3. 选择剧情模式
    print("\n📌 选择剧情模式:")
    mode_keys = list(DRAMA_MODES.keys())
    for i, key in enumerate(mode_keys, 1):
        m = DRAMA_MODES[key]
        print(f"   {i}. {m['name']} — {m['short']}")
    print()
    mode_choice = input("请选择 [1-5，默认1]: ").strip() or "1"
    if mode_choice.isdigit() and 1 <= int(mode_choice) <= len(mode_keys):
        mode = mode_keys[int(mode_choice) - 1]
    else:
        mode = "classic"

    # 4. 具体违规案例（必填）
    print("\n📌 请输入具体违规案例（必填，每个案例描述违规行为和违规点，输入空行结束）:")
    print("   格式：违规行为描述 | 违规点/审核依据 | 正确做法（可选）")
    violation_lines = []
    while True:
        line = input("   > ").strip()
        if not line:
            break
        violation_lines.append(line)
    violation_cases = "\n".join(violation_lines)

    if not violation_cases:
        print("❌ 必须提供至少一个违规案例，本 Skill 禁止自行编造案例")
        sys.exit(1)

    # 5. 目标时长（必填）
    print("\n📌 请选择目标时长:")
    print("   1. ~60秒（2个案例，4-5个场景，短平快）")
    print("   2. ~90秒（2-3个案例，6-8个场景，节奏适中，推荐）")
    print("   3. ~120秒（3个案例，8-10个场景，内容丰富）")
    print("   4. 自定义")
    duration_choice = input("请选择 [1-4，默认2]: ").strip() or "2"
    duration_map = {"1": 60, "2": 90, "3": 120}
    if duration_choice in duration_map:
        target_duration = duration_map[duration_choice]
    elif duration_choice == "4":
        custom = input("请输入目标时长（秒）: ").strip()
        target_duration = int(custom) if custom.isdigit() else 90
    else:
        target_duration = 90

    # 6. 补充要求
    extra = input("\n📌 补充要求（可选，直接回车跳过）: ").strip()

    # 7. 选择模式
    print("\n📌 生成模式:")
    print("   1. 调用 LLM API 直接生成脚本")
    print("   2. 仅生成 Prompt（复制到其他 AI 平台使用）")
    gen_mode = input("请选择 [1/2，默认2]: ").strip() or "2"

    print()

    if gen_mode == "1":
        config = load_config()
        if not config.get("api_key"):
            print("⚠️  尚未配置 API Key")
            api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
            if api_key:
                config["api_key"] = api_key
            else:
                print("   切换到 Prompt-only 模式...")
                gen_mode = "2"

    if gen_mode == "1":
        generate_script(industry, topic, mode, violation_cases, target_duration, extra, config)
    else:
        generate_prompt_only(industry, topic, mode, violation_cases, target_duration, extra)


def _interactive_brainstorm():
    """交互式头脑风暴"""
    industries = list(INDUSTRY_SCRIPTS.keys())
    print("\n📌 选择目标行业（可选）:")
    print("   0. 所有行业")
    for i, ind in enumerate(industries, 1):
        print(f"   {i}. {ind}")
    print()

    choice = input("请选择 [0-5，默认0]: ").strip() or "0"
    if choice == "0":
        industry_filter = "所有行业"
    elif choice.isdigit() and 1 <= int(choice) <= len(industries):
        industry_filter = industries[int(choice) - 1]
    else:
        industry_filter = choice

    preference = input("\n📌 有什么偏好方向吗？（直接回车跳过）: ").strip()
    count = input("\n📌 生成几个选题建议？[默认8]: ").strip()
    count = int(count) if count.isdigit() else 8

    config = load_config()
    if not config.get("api_key"):
        print("❌ 头脑风暴模式需要配置 LLM API Key")
        sys.exit(1)

    brainstorm(industry_filter, preference, count, config=config)


# ============================================================
# CodeBuddy 集成接口（供 Skill 调用）
# ============================================================

def codebuddy_generate(
    industry: str,
    topic: str,
    mode: str = "classic",
    violation_cases: str = "",
    target_duration: int = 90,
    extra_requirements: str = "",
    doc_content: str = None,
) -> dict:
    """
    CodeBuddy Skill 调用入口。

    返回 dict 包含:
        - prompt: 构建好的完整 Prompt
        - mode_info: 剧情模式信息
        - examples_source: 示例来源（online/local）

    注意：
    - violation_cases 必填，禁止自行编造违规案例
    - target_duration 必填，由用户指定目标时长
    - 实际 LLM 调用和腾讯文档写入由 CodeBuddy Agent 通过 MCP 完成，
      本函数只负责 Prompt 构建。
    """
    if not violation_cases:
        return {
            "error": "未提供违规案例。请先向用户确认具体的违规案例后再生成脚本。禁止自行编造。",
            "prompt": "",
            "mode_info": get_mode_info(mode),
            "examples_source": "none",
        }

    mode_info = get_mode_info(mode)

    # 加载历史脚本（仅作风格参考）
    if doc_content:
        examples = load_historical_scripts_online(industry, doc_content)
        source = "online"
    else:
        examples = load_historical_scripts_local(industry)
        source = "local"

    # 构建 Prompt
    prompt = build_prompt(
        industry, topic, mode,
        violation_cases, target_duration,
        extra_requirements, examples
    )

    return {
        "prompt": prompt,
        "mode_info": mode_info,
        "examples_source": source,
    }


def codebuddy_brainstorm(
    industry_filter: str = "所有行业",
    preference: str = "",
    suggestion_count: int = 8,
    doc_content: str = None,
) -> dict:
    """CodeBuddy 头脑风暴调用入口"""
    existing_topics = _summarize_existing_topics(doc_content)
    prompt = build_brainstorm_prompt(
        existing_topics, industry_filter,
        preference or "无特殊偏好", suggestion_count
    )
    return {"prompt": prompt}


# ============================================================
# CLI 入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="广告审核科普视频脚本 AI 生成器 v2.0",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python3 generate.py --interactive
  python3 generate.py --industry 游戏 --topic "版权侵权与虚假宣传"
  python3 generate.py --industry 美妆 --topic "夸大功效" --mode theater --cases 4
  python3 generate.py --brainstorm --industry 游戏
  python3 generate.py --industry 食品 --topic "虚假宣传" --prompt-only
        """,
    )

    parser.add_argument("--interactive", "-i", action="store_true", help="交互模式")
    parser.add_argument("--industry", type=str, help="行业类型")
    parser.add_argument("--topic", type=str, help="违规主题")
    parser.add_argument("--mode", type=str, default="classic",
                        choices=list(DRAMA_MODES.keys()),
                        help="剧情模式 (classic/theater/investigation/sitcom/free)")
    parser.add_argument("--violations", type=str, default="",
                        help="具体违规案例描述（必填，禁止自行编造）")
    parser.add_argument("--duration", type=int, default=90,
                        help="目标时长（秒），默认90")
    parser.add_argument("--extra", type=str, default="", help="补充要求")
    parser.add_argument("--prompt-only", action="store_true", help="仅生成 Prompt，不调用 LLM")
    parser.add_argument("--brainstorm", action="store_true", help="头脑风暴模式")
    parser.add_argument("--config", action="store_true", help="显示/编辑配置")

    args = parser.parse_args()

    if args.config:
        config = load_config()
        print("当前配置:")
        print(json.dumps(config, ensure_ascii=False, indent=2))
        print(f"\n配置文件路径: {CONFIG_FILE}")
        print(f"腾讯文档链接: {TENCENT_DOC_URL}")
        return

    if args.interactive or (not args.industry and not args.topic and not args.brainstorm):
        interactive_mode()
        return

    if args.brainstorm:
        config = load_config()
        if not config.get("api_key"):
            print("❌ 头脑风暴模式需要配置 LLM API Key")
            sys.exit(1)
        brainstorm(
            industry_filter=args.industry or "所有行业",
            preference=args.extra,
            config=config,
        )
        return

    if not args.industry or not args.topic:
        parser.error("需要同时提供 --industry 和 --topic")

    if args.prompt_only:
        generate_prompt_only(
            args.industry, args.topic, args.mode,
            args.violations, args.duration, args.extra
        )
    else:
        generate_script(
            args.industry, args.topic, args.mode,
            args.violations, args.duration, args.extra
        )


if __name__ == "__main__":
    main()
