// 保留 go run ./examples/sdk，和 go run ./demo 共用一个业务入口。
package main

import "github.com/puppylpg/agent-runtimes/frameworks/eino/demo/app"

func main() {
	app.Main()
}
