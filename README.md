# 🎬 风审脚本创作 — CodeBuddy Skill

广告审核科普视频脚本生成工具。一键生成"审核官拆解违规案例"系列短视频脚本，基于腾讯文档历史脚本库 few-shot 学习，支持 5 种剧情模式和头脑风暴。

## 🚀 安装方式

在 CodeBuddy 对话框中输入：

> 从 https://github.com/khrisle/Codebuddy-skills 安装 skill

CodeBuddy 会自动完成下载和安装。

## ✨ 功能特点

- 📝 5 种剧情模式：对比反差、悬念揭秘、角色扮演、数据冲击、故事线索
- 🧠 头脑风暴模式：快速生成创意选题
- 📚 基于历史优秀脚本 few-shot 学习
- 📄 自动同步到腾讯文档

## 📋 使用方式

安装后在 CodeBuddy 中说：

- "帮我写一个关于虚假宣传的脚本"
- "用对比反差模式写一个食品类违规案例脚本"
- "来一次头脑风暴，找找下一期选题"

## ⚙️ 配置

安装后需要在 `config.json` 中配置：

- `api_key`：你的 OpenAI API Key
- `tencent_doc_file_id`：你的腾讯文档 ID（用于同步脚本）

## 📄 License

MIT
