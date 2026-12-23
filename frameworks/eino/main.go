// 保留 go run . 的原生 ADK 入口。新示例从 go run ./sdk 开始。
package main

import (
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/direct"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/sdk/agent"
)

func main() {
	direct.Main("sdk", agent.Run)
}
