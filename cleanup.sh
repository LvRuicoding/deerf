#!/bin/bash

# 停止 Claude Code
pkill -f claude

# 1️⃣ 清理 .bashrc
sed -i '/ANTHROPIC_BASE_URL/d' ~/.bashrc
sed -i '/ANTHROPIC_MODEL/d' ~/.bashrc
sed -i '/ANTHROPIC_AUTH_TOKEN/d' ~/.bashrc

# 2️⃣ 清理 .zshrc (如果有)
sed -i '/ANTHROPIC_BASE_URL/d' ~/.zshrc 2>/dev/null
sed -i '/ANTHROPIC_MODEL/d' ~/.zshrc 2>/dev/null
sed -i '/ANTHROPIC_AUTH_TOKEN/d' ~/.zshrc 2>/dev/null

# 3️⃣ 清理 .bash_profile (如果有)
sed -i '/ANTHROPIC_BASE_URL/d' ~/.bash_profile 2>/dev/null
sed -i '/ANTHROPIC_MODEL/d' ~/.bash_profile 2>/dev/null
sed -i '/ANTHROPIC_AUTH_TOKEN/d' ~/.bash_profile 2>/dev/null

# 4️⃣ 清理 conda 环境脚本 (如果用了 conda)
find ~/miniconda3/etc/profile.d -name "*.sh" -exec sed -i '/ANTHROPIC_BASE_URL/d' {} \; 2>/dev/null
find ~/miniconda3/etc/profile.d -name "*.sh" -exec sed -i '/ANTHROPIC_MODEL/d' {} \; 2>/dev/null
find ~/miniconda3/etc/profile.d -name "*.sh" -exec sed -i '/ANTHROPIC_AUTH_TOKEN/d' {} \; 2>/dev/null

# 5️⃣ 清理系统级别（如果权限允许）
sudo sed -i '/ANTHROPIC_BASE_URL/d' /etc/environment 2>/dev/null
sudo sed -i '/ANTHROPIC_MODEL/d' /etc/environment 2>/dev/null
sudo sed -i '/ANTHROPIC_AUTH_TOKEN/d' /etc/environment 2>/dev/null

# 6️⃣ 删除 claude 配置
rm -rf ~/.claude ~/.cache/claude* ~/.cache/@anthropic*

echo "✅ 清理完成！"