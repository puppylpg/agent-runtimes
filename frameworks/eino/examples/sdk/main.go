// 业务方只使用 ordersdk 的 Config、Client、Request、Response，不引用 Eino API。
package main

import (
	"context"
	"flag"
	"fmt"
	"os"
	"os/signal"
	"strings"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/check"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/deepseek"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/ordersdk"
)

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, "[失败]", err)
		os.Exit(1)
	}
}

func run() error {
	checkOnly := flag.Bool("check", false, "使用本机模拟模型响应验证 SDK 消费者，不需要真实 Key")
	sharedDir := flag.String("shared-dir", "../../shared", "共享 JSON 所在目录")
	flag.Usage = func() {
		fmt.Fprintln(flag.CommandLine.Output(), "用法：go run ./examples/sdk [--check] [问题]\n真实运行读取 DEEPSEEK_API_KEY、DEEPSEEK_MODEL、DEEPSEEK_BASE_URL。")
		flag.PrintDefaults()
	}
	flag.Parse()
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	if *checkOnly {
		return check.SDK(ctx, *sharedDir, os.Stdout)
	}

	// 应用层决定配置来源。示例读取环境变量，其他调用方也可以用自己的配置系统。
	config, err := deepseek.FromEnv()
	if err != nil {
		return err
	}
	// New 加载可复用的订单快照。模型配置和数据路径在这里确定，每次提问只需传 Prompt。
	client, err := ordersdk.New(ordersdk.Config{
		APIKey: config.APIKey, BaseURL: config.BaseURL, Model: config.Model, SharedDir: *sharedDir,
	})
	if err != nil {
		return err
	}
	// Run 负责从提问到最终回答的所有轮次。空 Prompt 会启用共享场景中的默认问题。
	response, err := client.Run(ctx, ordersdk.Request{Prompt: strings.Join(flag.Args(), " ")})
	if err != nil {
		return err
	}
	// Run 返回时工具已经执行完毕。直接遍历配对好的参数和结果，无需处理 Eino 的事件类型。
	for _, call := range response.ToolCalls {
		fmt.Printf("[调用工具] %s %s\n[工具结果] %s\n", call.Name, call.Arguments, call.Result)
	}
	fmt.Printf("\n[最终回答]\n%s\n", response.Answer)
	return nil
}
