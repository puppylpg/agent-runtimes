// 兼容旧命令 go run .，复用 sdks/eino 里的 ADK 示例。
package main

import (
	"github.com/puppylpg/agent-runtimes/sdks/eino/agent"
	"github.com/puppylpg/agent-runtimes/shared/eino/direct"
)

func main() {
	direct.Main("frameworks/eino", ".", agent.Run)
}
