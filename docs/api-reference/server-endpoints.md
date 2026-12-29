---
description: The MCP endpoint, health probes and metrics on vayl-server.
icon: plug
---

# Server endpoints

## MCP endpoint

{% openapi-operation spec="vayl-server" path="/mcp" method="post" %}
[OpenAPI vayl-server](https://raw.githubusercontent.com/ac12644/vayl/main/openapi/vayl-server.yaml)
{% endopenapi-operation %}

## Health probes

{% openapi-operation spec="vayl-server" path="/healthz" method="get" %}
[OpenAPI vayl-server](https://raw.githubusercontent.com/ac12644/vayl/main/openapi/vayl-server.yaml)
{% endopenapi-operation %}

{% openapi-operation spec="vayl-server" path="/readyz" method="get" %}
[OpenAPI vayl-server](https://raw.githubusercontent.com/ac12644/vayl/main/openapi/vayl-server.yaml)
{% endopenapi-operation %}

## Metrics

{% openapi-operation spec="vayl-server" path="/metrics" method="get" %}
[OpenAPI vayl-server](https://raw.githubusercontent.com/ac12644/vayl/main/openapi/vayl-server.yaml)
{% endopenapi-operation %}
