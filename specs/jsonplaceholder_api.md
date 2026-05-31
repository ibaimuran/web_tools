# JSONPlaceholder API 业务规范

## 1. 基础信息
- 接口地址：`https://jsonplaceholder.typicode.com`
- 请求方式：GET
- 接口类型：免费 Fake REST API（专为测试设计）

## 2. 资源端点
| 端点 | 数量 | 说明 |
| ---- | ---- | ---- |
| /posts | 100 | 博客文章 |
| /comments | 500 | 评论 |
| /albums | 100 | 相册 |
| /photos | 5000 | 照片 |
| /todos | 200 | 待办事项 |
| /users | 10 | 用户 |

## 3. 参数说明
- 查询字符串参数（如 `?id=1`、`?userId=1`）可用于筛选
- 参数不合法时仍返回 200（空数组/空对象）
- 无 API Key 机制，无需认证

## 4. 成功响应结构

### /posts
```json
[{"userId": 1, "id": 1, "title": "...", "body": "..."}]
```

### /comments
```json
[{"postId": 1, "id": 1, "name": "...", "email": "...", "body": "..."}]
```

### /users（嵌套结构，适合 Schema 断言）
```json
[{"id": 1, "name": "...", "username": "...", "email": "...", "address": {"street": "...", "city": "..."}, "phone": "...", "company": {"name": "..."}}]
```

## 5. 测试场景清单

### 正常场景
1. 不传参数获取全量数据 → 200
2. 传有效 ID 获取单条 → 200
3. 传有效筛选参数 → 200

### 参数异常
4. 传 0/-1/超范围 ID → 200（返回空）
5. 传非数字参数 → 200（忽略）
6. 传特殊字符 → 200

### 响应校验
7. Content-Type: application/json
8. 响应字段结构与 schema 一致
9. 响应时间 < 10s
10. 数组长度校验（不传参时返回该资源全量数据）
