// Package deepseek 让三个 CLI 共用一套模型配置。它放在 internal 下，供演示程序内部使用。
package deepseek

import (
	"fmt"
	"net/url"
	"os"
	"strings"
)

// Config 包含密钥。排查问题时可以单独打印模型名，避免把整个结构体写入日志。
type Config struct {
	APIKey, BaseURL, Model string
}

// FromEnv 与 shared/deepseek_config.py 对齐，读取启动进程继承的环境变量。
// 在 zsh 里需要用 export 让子进程继承变量，Go 代码无需解析 ~/.zshrc。
func FromEnv() (Config, error) {
	c := Config{
		APIKey:  strings.TrimSpace(os.Getenv("DEEPSEEK_API_KEY")),
		Model:   strings.TrimSpace(os.Getenv("DEEPSEEK_MODEL")),
		BaseURL: strings.TrimRight(strings.TrimSpace(os.Getenv("DEEPSEEK_BASE_URL")), "/"),
	}
	if c.APIKey == "" {
		return Config{}, fmt.Errorf("未设置 DEEPSEEK_API_KEY。请先在启动程序的终端 export，或使用 --check")
	}
	if c.Model == "" {
		c.Model = "deepseek-flash"
	}
	if c.BaseURL == "" {
		c.BaseURL = "https://api.deepseek.com"
	}
	// 适配器会自行追加 /chat/completions。提前拦截完整接口地址，避免路径被拼接两次。
	u, err := url.Parse(c.BaseURL)
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.Hostname() == "" ||
		u.User != nil || u.RawQuery != "" || u.Fragment != "" ||
		strings.HasSuffix(u.Path, "/chat/completions") || strings.HasSuffix(u.Path, "/messages") || strings.HasSuffix(u.Path, "/responses") {
		return Config{}, fmt.Errorf("DEEPSEEK_BASE_URL 应填写 API 根地址，例如 https://api.deepseek.com")
	}
	// 也兼容仓库里 Messages 示例使用的地址。切回 Chat Completions 时去掉 /anthropic。
	// 官方域名可省略 /v1，自建网关的 /v1 可能参与路由，需要保留。
	c.BaseURL = strings.TrimSuffix(strings.TrimSuffix(c.BaseURL, "/anthropic/v1"), "/anthropic")
	if strings.EqualFold(u.Hostname(), "api.deepseek.com") {
		c.BaseURL = strings.TrimSuffix(c.BaseURL, "/v1")
	}
	return c, nil
}
