// Package direct 统一手写循环与 ADK 两个入口的参数、超时和验证。
// 两个入口拿到完全相同的 Eino 模型、工具和指令，方便单独比较执行方式。
package direct

import (
	"context"
	"flag"
	"fmt"
	"io"
	"os"
	"os/signal"
	"path"
	"strings"
	"time"

	"github.com/cloudwego/eino/components/model"
	"github.com/cloudwego/eino/components/tool"

	"github.com/puppylpg/agent-runtimes/shared/eino/check"
	"github.com/puppylpg/agent-runtimes/shared/eino/deepseek"
	"github.com/puppylpg/agent-runtimes/shared/eino/orderdemo"
)

type RunFunc func(context.Context, model.ToolCallingChatModel, tool.InvokableTool, string, string, io.Writer) (string, error)

// ParseFlags 允许从仓库根目录或两个 Eino 项目目录直接运行命令。
func ParseFlags(project, target string) (mockLLM bool, sharedDir, prompt string) {
	dir := "../../shared"
	if _, err := os.Stat("shared/orders.json"); err == nil {
		dir = "shared"
		target = "./" + path.Join(project, target)
	}
	flag.BoolVar(&mockLLM, "mock_llm", false, "在本机模拟模型回复，检查工具和完整循环，无需 API Key")
	flag.StringVar(&sharedDir, "shared-dir", dir, "共享 JSON 所在目录（相对于当前工作目录）")
	flag.Usage = func() {
		fmt.Fprintf(flag.CommandLine.Output(), "用法：go run %s [--mock_llm] [--shared-dir 目录] [你的问题]\n", target)
		fmt.Fprintln(flag.CommandLine.Output(), "真实运行读取 DEEPSEEK_API_KEY、DEEPSEEK_MODEL、DEEPSEEK_BASE_URL。")
		flag.PrintDefaults()
	}
	flag.Parse()
	return mockLLM, sharedDir, strings.TrimSpace(strings.Join(flag.Args(), " "))
}

func Main(project, target string, run RunFunc) {
	mockLLM, sharedDir, prompt := ParseFlags(project, target)
	if err := execute(run, mockLLM, sharedDir, prompt); err != nil {
		fmt.Fprintln(os.Stderr, "[失败]", err)
		os.Exit(1)
	}
}

func execute(run RunFunc, mockLLM bool, sharedDir, prompt string) error {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	ctx, cancel := context.WithTimeout(ctx, 3*time.Minute)
	defer cancel()
	orders, scenario, err := orderdemo.Load(sharedDir)
	if err != nil {
		return err
	}
	orderTool, err := orderdemo.NewTool(orders)
	if err != nil {
		return fmt.Errorf("创建 get_order 工具: %w", err)
	}

	var config deepseek.Config
	if mockLLM {
		if err := check.Tool(ctx, orderTool, orders, scenario, os.Stdout); err != nil {
			return err
		}
		server := check.NewServer(orders)
		defer server.Close()
		config = deepseek.Config{APIKey: "offline-fixture", BaseURL: server.URL + "/v1", Model: "offline-fixture"}
	} else {
		config, err = deepseek.FromEnv()
		if err != nil {
			return err
		}
	}
	if prompt == "" {
		prompt = scenario.DefaultPrompt
	}
	chat, closeIdle, err := deepseek.NewModel(ctx, config)
	if err != nil {
		return fmt.Errorf("创建 ChatModel: %w", err)
	}
	defer closeIdle()
	fmt.Printf("[用户] %s\n[Agent 已启动] model=%s\n", prompt, config.Model)
	answer, err := run(ctx, chat, orderTool, scenario.SystemPrompt, prompt, os.Stdout)
	if err != nil {
		return err
	}
	if mockLLM {
		if !strings.Contains(answer, fmt.Sprintf("%g 元", float64(scenario.ExpectedTotalAmountCents)/100)) {
			return fmt.Errorf("最终答案与共享金额不一致")
		}
		fmt.Println("[循环检查通过] 已核对四次工具调用的结果与调用 ID，未请求真实模型。")
	}
	fmt.Printf("\n[最终回答]\n%s\n", answer)
	return nil
}
