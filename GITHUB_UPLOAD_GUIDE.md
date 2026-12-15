# 发布前检查

在独立代码副本中工作。把真实记忆根目录放在仓库外。样例一律从零虚构，避免对真实聊天逐句改名后发布。

1. 用 `git status --short -uall` 检查文件。逐个指定要暂存的路径。检查提交署名和邮箱，使用已验证的公开标识或 GitHub 提供的隐私邮箱。
2. 审阅 `git diff --cached` 和 `git diff --cached --check`。提交后在干净副本运行下列命令。每项都应成功。

```sh
python3 scripts/verify_suite.py
python3 scripts/sync_drift_check.py
python3 scripts/hygiene_scan.py
python3 -m unittest discover -s tests
python3 -m pyramid demo
```

3. 扫描器读取 Git 跟踪路径的工作树内容。它不验证历史、提交署名或自然语言中的私人故事。人工核对每个待发布提交、附件和 CI 输出。确认没有新增个人信息、密钥、真实会话或本机配置。
4. 获得发布授权后再推送。源码包只从审核过的提交导出，排除 Git 历史和未跟踪内容。发现历史泄露时单独处理，删除当前版本中的文字不会清除旧提交。
