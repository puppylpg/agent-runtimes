// 业务方只使用 customsdk 的 Config、Client、Request、Response，不引用 Eino API。
package app

import (
	"context"
	"flag"
	"fmt"
	"os"
	"os/signal"
	"strings"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/custom_sdk"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/deepseek"
)

func Main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, "[失败]", err)
		os.Exit(1)
	}
}

func run() error {
	checkOnly := flag.Bool("check", false, "使用本机模拟模型响应验证 SDK 消费者，不需要真实 Key")
	sharedDir := flag.String("shared-dir", "../../shared", "共享 JSON 所在目录")
	flag.Usage = func() {
		fmt.Fprintln(flag.CommandLine.Output(), "用法：go run ./demo [--check] [--shared-dir ../../shared] [问题]\n真实运行读取 DEEPSEEK_API_KEY、DEEPSEEK_MODEL、DEEPSEEK_BASE_URL。")
		flag.PrintDefaults()
	}
	flag.Parse()
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	if *checkOnly {
		return checkSDK(ctx, *sharedDir, os.Stdout)
	}

	// 应用层决定配置来源。示例读取环境变量，其他调用方也可以用自己的配置系统。
	config, err := deepseek.FromEnv()
	if err != nil {
		return err
	}
	response, err := ask(ctx, customsdk.Config{
		APIKey: config.APIKey, BaseURL: config.BaseURL, Model: config.Model, SharedDir: *sharedDir,
	}, strings.Join(flag.Args(), " "))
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

// ask 是业务方调用 SDK 的全部代码。--check 与真实运行都从这里发起请求。
func ask(ctx context.Context, config customsdk.Config, prompt string) (customsdk.Response, error) {
	// New 加载订单快照。服务里可复用 client，每次 Run 的消息历史相互独立。
	client, err := customsdk.New(config)
	if err != nil {
		return customsdk.Response{}, err
	}
	return client.Run(ctx, customsdk.Request{Prompt: prompt})
}
