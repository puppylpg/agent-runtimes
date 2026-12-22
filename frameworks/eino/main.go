// 直接构建入口（go run .）。沿着 run → runOrderAgent 可以看到一条完整调用链。
// 对照 examples/sdk/main.go，观察哪些步骤可以封装进业务 SDK。
package main

import (
	"context"
	"flag"
	"fmt"
	"os"
	"os/signal"
	"strings"
	"time"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/check"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/deepseek"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/orderdemo"
)

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, "[失败]", err)
		os.Exit(1)
	}
}

func run() error {
	checkOnly := flag.Bool("check", false, "检查共享数据及真实本地工具，不调用模型、不需要 API Key")
	sharedDir := flag.String("shared-dir", "../../shared", "共享 JSON 所在目录（相对于当前工作目录）")
	flag.Usage = func() {
		fmt.Fprintln(flag.CommandLine.Output(), "用法：go run . [--check] [--shared-dir ../../shared] [你的问题]\n默认查询两笔订单。真实运行读取 DEEPSEEK_API_KEY、DEEPSEEK_MODEL、DEEPSEEK_BASE_URL。")
		flag.PrintDefaults()
	}
	flag.Parse()
	// 先把共享文件读成 Go 对象，再将订单表交给工具。模型按订单号查询时，
	// 只会收到该次查询的结果，无需把整个 orders.json 放进提示词。
	orders, scenario, err := orderdemo.Load(*sharedDir)
	if err != nil {
		return err
	}
	orderTool, err := orderdemo.NewTool(orders)
	if err != nil {
		return fmt.Errorf("创建 get_order 工具: %w", err)
	}
	if *checkOnly {
		// 复用真实运行时的工具实例。把这一步放在 FromEnv 前，离线练习无需密钥。
		return check.Tool(context.Background(), orderTool, orders, scenario, os.Stdout)
	}

	config, err := deepseek.FromEnv()
	if err != nil {
		return err
	}
	prompt := strings.TrimSpace(strings.Join(flag.Args(), " "))
	if prompt == "" {
		prompt = scenario.DefaultPrompt
	}
	// 同一个 ctx 贯穿模型和工具的多次调用。按 Ctrl+C 或超过总时限都会取消任务。
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	ctx, cancel := context.WithTimeout(ctx, 3*time.Minute)
	defer cancel()
	fmt.Printf("[用户] %s\n[Agent 已启动] model=%s\n", prompt, config.Model)
	return runOrderAgent(ctx, config, scenario.SystemPrompt, prompt, orderTool, os.Stdout)
}
