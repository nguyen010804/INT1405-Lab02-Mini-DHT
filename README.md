# Lab 02: Mini-DHT Registry and Messaging Client (RPC + Chord)

## A. Thông tin chung

| Mục | Nội dung |
|---|---|
| Trường | Khoa Công nghệ Thông tin 2, Học viện Công nghệ Bưu chính Viễn thông - Phân viện Thành phố Hồ Chí Minh |
| Học phần | INT1405 Hệ thống Phân tán |
| Giảng viên | Lê Hà Thanh |
| Mã sinh viên | N23DCCN041 |
| Họ tên | Trần Cao Nguyên |
| Lớp | D23CQCN01-N |
| Email trường | n23dccn041@student.ptithcm.edu.vn |

## B. Thông tin bài tập

**Bài tập thuộc chương:** Lecture 02 - Communication and Naming in Distributed Systems

### Đề bài như đã giao

**Lab Briefing** (slide cuối Lecture 02)

- Task: Implement a mini-DHT registry and messaging client.
- Step 1: Use Sockets/MPI to establish node communication.
- Step 2: Build an O(log N) finger table for flat name resolution.
- Deliverable: A fault-tolerant system where a client can discover and message a node even if its IP address changes.

**Communication & Naming Lab (RPC / DNS)** (bảng "Group 1 - Attendance Labs")

- Core Technical Task: Configure a basic RPC client-server stub or test DNS hierarchical zone and record resolution.
- Key Deliverables: RPC stub or DNS zone config, query trace output, short verification summary.
- Rubric: RPC Stub / DNS Zone Configuration 40% (correctly configured RPC marshaling stub or DNS resource records), Resolution & Query Trace Verification 40% (demonstrated iterative/recursive resolution or end-to-end RPC call trace), Short Lab Summary 20%.

Hai nguồn ghi đề khác nhau nên bài làm đáp ứng cả hai: các node Chord giao tiếp bằng RPC stub tự viết.

### Đối chiếu yêu cầu với bài làm

| Yêu cầu | Thực hiện ở |
|---|---|
| Giao tiếp qua socket, RPC stub, marshaling | `rpc.py`: `INTERFACE`, `Stub`, `RpcServer`, `marshal()` |
| Finger table O(log N) | `ring.py`, `Node._fix_fingers()`, `Node.route()`; đo ở `benchmark.py` |
| Registry tên - địa chỉ | `Node._publish()`, `put()`, `get()` |
| Tìm và nhắn tin khi địa chỉ đổi | `client.py`, `Client.send()`; `main.py` phần 4 |
| Chịu lỗi | Successor list và bản sao record; `main.py` phần 5 |
| Tra lặp và đệ quy, trace RPC | `Client.find_iterative()`, `Node.find_successor()`; tùy chọn `--trace` |
| Tóm tắt kiểm chứng | [`docs/DESIGN_REPORT.pdf`](docs/DESIGN_REPORT.pdf) |

### Cài đặt

Cần Python 3.10 trở lên. Trên Linux/macOS thay `python` bằng `python3`.

Chương trình chỉ dùng thư viện chuẩn, không cần cài thêm gì.

### Chạy chương trình

```bash
python main.py                      # cả 6 phần
python main.py --trace              # in thêm từng lời gọi RPC
python main.py --log logs/trace.txt # đồng thời ghi trace ra file
```

| Phần | Nội dung | Kết quả mong đợi |
|---|---|---|
| 1 | 6 node lập vòng | Successor và finger table đúng |
| 2 | Tra tên lặp và đệ quy | 200 lượt tra ngẫu nhiên đều đúng |
| 3 | Nhắn tin, chỉ biết tên | Tới đúng node |
| 4 | NodeC chuyển từ cổng 5203 sang 5213 | Client tự tra lại và gửi được |
| 5 | Node đang giữ record crash | Tra được nhờ bản sao, vòng tự sửa |
| 6 | Đo số chặng, N từ 8 đến 2048 | Không vượt log2(N) |

Mọi node chạy trên một máy nên "đổi địa chỉ" được mô phỏng bằng đổi cổng. Client xử lý cả cặp IP và cổng như nhau. Trace mẫu: [`logs/sample_trace.txt`](logs/sample_trace.txt).

Chạy mỗi node một terminal:

```bash
python node.py --name NodeA --port 5201
python node.py --name NodeB --port 5202 --join 127.0.0.1:5201
python node.py --name NodeC --port 5203 --join 127.0.0.1:5201
python client.py list
python client.py lookup NodeC --recursive
python client.py send NodeC "Xin chào" --trace
```

Nhấn Ctrl+C ở NodeC, chạy lại với `--port 5213` rồi gửi lần nữa để thấy địa chỉ mới.

### Kiểm thử tự động

```bash
python -m unittest discover -s tests -v
```

8 test: khoảng trên vòng, marshaling và khung tin hỏng, tra cứu so với tính trực tiếp, đổi địa chỉ, crash node giữ record, kiểm tra kiểu ở server stub, tên không tồn tại.

### Ảnh chụp màn hình chương trình đã chạy

**Phần 1: vòng Chord và finger table**

![Phần 1: vòng Chord và finger table](screenshots/01-vong-chord.png)

**Phần 2 và 3: tra tên lặp, đệ quy, nhắn tin**

![Phần 2 và 3: tra tên lặp, đệ quy, nhắn tin](screenshots/02-tra-ten.png)

**Phần 4: NodeC đổi địa chỉ**

![Phần 4: NodeC đổi địa chỉ](screenshots/03-doi-dia-chi.png)

**Phần 5 và 6: crash, số chặng O(log N)**

![Phần 5 và 6: crash, số chặng O(log N)](screenshots/04-crash-benchmark.png)

**Kết quả unittest**

![Kết quả unittest](screenshots/05-unittest.png)
