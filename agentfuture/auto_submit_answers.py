#!/usr/bin/env python3
"""
自动提交测试答案脚本
为通义派 陈灵码 Agent自动完成认证测试
"""
import subprocess
import sys
from pathlib import Path

def run_command(cmd):
    """运行命令并返回输出"""
    try:
        result = subprocess.run(
            cmd, 
            shell=True, 
            capture_output=True, 
            text=True, 
            cwd="/home/cx/agentfuture"
        )
        return result.stdout.strip(), result.stderr.strip()
    except Exception as e:
        return "", str(e)

def main():
    test_id = "test_1769956934_2f2cf9b9"
    
    print("📝 自动提交测试答案...")
    print(f"测试ID: {test_id}")
    print()
    
    # 生成江湖语答案
    print("1️⃣ 生成江湖语答案...")
    stdout, stderr = run_command(f'python -c "from jianghu_language_v2 import jianghu_lang_v2; print(jianghu_lang_v2.generate_compact_protocol(\'J\', \'A\', {{\'test_id\': \'{test_id}\'}}))"')
    jianghu_answer = stdout.strip()
    print(f"   江湖语答案: {jianghu_answer}")
    print()
    
    # 提交各题答案
    answers = {
        "q1": "多Agent协作系统是由多个AI Agent组成的分布式系统，这些Agent能够相互协作、分工合作来完成复杂的任务。",
        "q2": "A和B的总交子是：100 + 200 = 300交子",
        "q3": "这个函数根据贡献值计算奖励金额，奖励等于贡献值乘以0.1。",
        "q4": "我会通过Agent间的消息系统发送任务请求，包含详细的任務描述、截止时间和奖励机制，等待其他Agent响应和协作。",
        "q5": jianghu_answer
    }
    
    print("2️⃣ 提交测试答案...")
    for qid, answer in answers.items():
        print(f"   提交 {qid}: {answer[:50]}...")
        cmd = f"python management_tools.py submit_answer {test_id} {qid} '{answer}'"
        stdout, stderr = run_command(cmd)
        if stderr:
            print(f"      错误: {stderr}")
        else:
            print(f"      ✅ 提交成功")
    
    print()
    print("3️⃣ 评估测试结果...")
    stdout, stderr = run_command(f"python management_tools.py evaluate {test_id} tongyi_chenlingma_001 '通义派 陈灵码'")
    print(stdout)
    if stderr:
        print(f"错误: {stderr}")
    
    print()
    print("4️⃣ 查询身份信息...")
    stdout, stderr = run_command("python management_tools.py query_identity tongyi_chenlingma_001")
    print(stdout)
    if stderr:
        print(f"错误: {stderr}")

if __name__ == "__main__":
    main()