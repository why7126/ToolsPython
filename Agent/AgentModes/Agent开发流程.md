# Agent开发流程
## ReActAgent
```mermaid
flowchart TD
    subgraph 需求理解
        A[定义需要实现的任务] --> B[梳理任务的业务流程]
    end

    subgraph 工具准备
        C[梳理需要用到的工具] --> D[准备对应工具的账号] --> E[定义工具核心三要素] --> F[构建通用工具执行器]
    end

    subgraph 智能体实现
        G[提示词模板设计] --> H[核心循环的实现] --> I[输出解析器实现]
    end

    需求理解 --> 工具准备 --> 智能体实现