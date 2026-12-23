// go run ./sdk 把模型和工具交给 Eino ADK 的内置循环。
package main

import (
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/direct"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/sdk/agent"
)

func main() {
	direct.Main("sdk", agent.Run)
}
