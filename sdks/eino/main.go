// go run . 把模型和工具交给 Eino ADK 的内置循环。
package main

import (
	"github.com/puppylpg/agent-runtimes/sdks/eino/agent"
	"github.com/puppylpg/agent-runtimes/shared/eino/direct"
)

func main() {
	direct.Main("sdks/eino", ".", agent.Run)
}
