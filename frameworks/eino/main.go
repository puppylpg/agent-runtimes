// 保留 go run . 的原生 ADK 入口。新示例从 go run ./preset 开始。
package main

import (
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/direct"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/preset/agent"
)

func main() {
	direct.Main("preset", agent.Run)
}
