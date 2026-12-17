# TheChaos Qwen3.5-9B v5 — Hồ Sơ Mô Hình "Khí Quyển"

> **Tóm tắt:** `TheChaos-Qwen3.5-9B-v5` là **mô hình "khí quyển" (Atmosphere Model)** dạng LoRA adapter trên nền `Qwen/Qwen3.5-9B`. Mô hình đọc kịch bản hoặc phụ đề video tiếng Việt trước khi đăng để dự đoán **mức nhiệt tương tác** và **khí quyển thái độ phản ứng** của cộng đồng người xem YouTube Việt Nam, làm **lớp tham khảo cho model planner** khi so giữa 2 mẫu A/B. Mô hình không dùng cho việc viết, chấm hay duyệt bài.

---

## 1. Mô hình làm gì?

Thay vì đóng vai chuyên gia đi kiểm chứng đúng/sai kiến thức, `TheChaos-Qwen3.5-9B-v5` tập trung đọc **nhịp điệu, cách đặt vấn đề và cấu trúc câu chữ** của kịch bản để ước lượng:

1. **Phân phối xác suất 4 mức nhiệt (`p_heat`):** `nguoi`, `thuong`, `tranh_cai`, `viral` (kèm độ phân vân `heat_entropy_bits`).
2. **Phổ phản ứng mẫu của người xem:** bình luận tích cực, trung lập, cà khịa/tranh cãi, chuỗi đáp lời ngắn (`  ↳ `), hoặc im lặng (`[KHONG_PHAN_HOI]`) nếu nội dung nhạt.

```mermaid
flowchart LR
    A["Biến thể kịch bản A / B"] --> B["TheChaos Qwen3.5-9B v5"]
    B --> C["Chế độ 1: Log-prob<br/>(p_heat 4 mức nhiệt + entropy)"]
    B --> D["Chế độ 2: Rollout K = 10..20<br/>(Tỷ lệ im lặng, chuỗi đáp lời, phổ thái độ)"]
    C --> G["Dự đoán giữa A và B<br/>để planner tham khảo"]
    D --> G
```

- **Phần đáng tham khảo:** Vector xác suất `p_heat`, độ phân vân (`heat_entropy_bits`), tỷ lệ `[KHONG_PHAN_HOI]`, tỷ lệ tạo chuỗi đáp lời (`↳`) và phân bố thái độ qua `K` lượt sinh.
- **Phần nên xem là nhiễu bề mặt:** Danh từ riêng hoặc chi tiết kiến thức nền mà mô hình tự điền thêm vào bình luận khi kịch bản không cung cấp đủ bối cảnh.

---

## 2. Thông số kỹ thuật

| Hạng mục | Thông số |
| :--- | :--- |
| **Tên model** | `TheChaos-Qwen3.5-9B-v5` |
| **Model nền (Base)** | `Qwen/Qwen3.5-9B` |
| **Loại trọng số** | LoRA adapter (`adapter_model.safetensors`) |
| **Kích thước adapter** | `160.492.456 bytes` (`153 MiB`), `40.108.032` tham số (`40,1M`) |
| **Cấu hình LoRA** | `r = 16`, `lora_alpha = 32`, `lora_dropout = 0.1` |
| **Module áp dụng (10 module)** | `q_proj`, `k_proj`, `v_proj`, `o_proj`, `gate_proj`, `up_proj`, `down_proj`, `in_proj_qkv`, `in_proj_z`, `out_proj` |
| **Phạm vi dữ liệu huấn luyện** | `8.292` mẫu từ `1.615` video trên `130` kênh YouTube Việt Nam |

---

## 3. Yêu cầu phần cứng & Môi trường chạy

Mô hình được kiểm định chạy ổn định trên máy cục bộ gắn **RTX 4060 8 GB VRAM** (cấu hình 4-bit NF4 + BF16 `lm_head` + đặt bảng `embed_tokens` trên CPU):

- **VRAM:** `5,56 GB` sau khi nạp xong; đỉnh `6,27 GB` khi sinh song song `batch_size = 4`.
- **RAM hệ thống:** Cần khoảng `4–6 GB` trống để giữ `embed_tokens` trên CPU và bộ đệm nạp trọng số.
- **Tốc độ thực đo (khi có đủ 2 nhân tăng tốc `causal-conv1d` và `flash-linear-attention`):**
  - Thời gian nạp model: `14,3 giây`.
  - Thời gian sinh `K = 20` lượt phản ứng: `49,5 giây`.
- **Bộ thư viện đã xác minh:**
  - `Python 3.12.14`
  - `PyTorch 2.15.0+cu134` (`CUDA 13.4`)
  - `transformers 5.23.0`
  - `peft 0.21.3`
  - `bitsandbytes 0.50.2`
  - `flash-linear-attention 0.6.1`
  - `causal-conv1d 1.7.0`

---

## 4. Chuẩn đầu vào & đầu ra (Prompt Contract)

Bắt buộc giữ đúng **System Prompt**, cấu trúc thẻ của **User Prompt** và **tắt chế độ suy luận nội bộ (`enable_thinking=False`)** để phân phối xác suất giữ đúng chuẩn đã kiểm định.

### 4.1. System Prompt (nguyên văn)
```text
Bạn là TheChaos — mô hình giả lập phản ứng tự nhiên của cộng đồng người xem YouTube Việt Nam dựa trên kịch bản/phụ đề video trước khi đăng. Hãy dự đoán mức độ tương tác thực tế ([MUC_NHIET: nguoi | thuong | tranh_cai | viral]) và sinh đúng một phản hồi khả dĩ của người xem (tích cực, trung lập, cà khịa/tranh cãi, chuỗi đối đáp ngắn, hoặc [KHONG_PHAN_HOI] nếu nội dung nhạt).
```

### 4.2. Cấu trúc User Prompt
```text
[NEN_TANG] youtube_shorts
[THOI_LUONG] ngan_duoi_90s
[NHOM] <ten_nhom_noi_dung_hoac_tong_hop>
[CO_KENH] <nho | vua | lon>
[TIEU_DE] <tieu_de_video>
[NOI_DUNG]
<kich_ban_hoac_phu_de_video>
```

> **Gợi ý cho kịch bản mới chưa thuộc cụm kênh cụ thể:** Có thể đặt `[NHOM] tong_hop` và `[CO_KENH] vua` (trong bài thử mù, đổi sang nhóm chung vẫn giữ ổn định xu hướng xác suất).

### 4.3. Định dạng đầu ra
Mỗi lượt sinh hợp lệ luôn mở đầu bằng dòng nhãn nhiệt, theo sau là một phản hồi hoặc thẻ im lặng:
```text
[MUC_NHIET: nguoi | thuong | tranh_cai | viral]
<nội dung bình luận, có thể kèm chuỗi đáp lời bắt đầu bằng "  ↳ ", hoặc [KHONG_PHAN_HOI]>
```

---

## 5. Cách dùng (Python)

### 5.1. Hai chế độ suy luận
1. **Chế độ 1 — Đọc xác suất nhiệt (`log-prob`, nhanh và xác định):** Tính trực tiếp phân phối xác suất trên 4 nhãn `[MUC_NHIET: nguoi | thuong | tranh_cai | viral]` ở đầu câu trả lời. Phù hợp để so nhanh mẫu A với mẫu B.
2. **Chế độ 2 — Sinh phổ thái độ (`K = 10..20` lượt):** Tham số khuyến nghị:
   - `do_sample=True`, `temperature=0.85`, `top_p=0.92`, `repetition_penalty=1.08`, `max_new_tokens=80`
   - `batch_size=4` (tự hạ xuống `2` hoặc `1` nếu kịch bản dài hơn `1.500` token).

### 5.2. Lưu ý khi nạp adapter trên GPU 8 GB
Adapter mang tiền tố khóa `base_model.model.model.language_model.`. Khi nạp bằng `AutoModelForCausalLM` (chỉ nạp phần văn bản để tiết kiệm VRAM), cần đổi tiền tố này thành `base_model.model.model.` trước khi gọi `PeftModel.from_pretrained`.

### 5.3. Mã mẫu tích hợp (chạy trên GPU 8 GB)

```python
import json
import math
import os
import shutil
import torch
import torch.nn as nn
import torch.nn.functional as F
from accelerate.hooks import remove_hook_from_module
from peft import PeftModel
from safetensors import safe_open
from safetensors.torch import save_file
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

# Đặt đường dẫn qua biến môi trường hoặc thay bằng thư mục chứa model trên máy chạy
MODEL_DIR = os.environ.get("THECHAOS_BASE_MODEL", "/path/to/Qwen3.5-9B")
SRC_ADAPTER = os.environ.get("THECHAOS_ADAPTER_DIR", "/path/to/qwen35_9b_v5_adapter")
CAUSAL_ADAPTER = "/tmp/qwen35_9b_v5_causal_adapter"

SYSTEM_PROMPT = (
    "Bạn là TheChaos — mô hình giả lập phản ứng tự nhiên của cộng đồng người xem YouTube Việt Nam "
    "dựa trên kịch bản/phụ đề video trước khi đăng. Hãy dự đoán mức độ tương tác thực tế "
    "([MUC_NHIET: nguoi | thuong | tranh_cai | viral]) và sinh đúng một phản hồi khả dĩ của người xem "
    "(tích cực, trung lập, cà khịa/tranh cãi, chuỗi đối đáp ngắn, hoặc [KHONG_PHAN_HOI] nếu nội dung nhạt)."
)
HEAT_TIERS = ["nguoi", "thuong", "tranh_cai", "viral"]


class EmbedTrenCPU(nn.Module):
    def __init__(self, weight: torch.Tensor):
        super().__init__()
        self.weight = weight

    def forward(self, ids: torch.Tensor) -> torch.Tensor:
        return F.embedding(ids.cpu(), self.weight).to(ids.device, non_blocking=True)


def _read_base_tensor(model_dir: str, suffix: str) -> torch.Tensor:
    idx = json.load(open(os.path.join(model_dir, "model.safetensors.index.json")))["weight_map"]
    keys = [k for k in idx if k.endswith(suffix) and "visual" not in k and "mtp" not in k]
    assert len(keys) == 1, keys
    with safe_open(os.path.join(model_dir, idx[keys[0]]), "pt") as f:
        return f.get_tensor(keys[0])


def _prepare_causal_adapter(src: str, dst: str) -> str:
    os.makedirs(dst, exist_ok=True)
    shutil.copy2(os.path.join(src, "adapter_config.json"), os.path.join(dst, "adapter_config.json"))
    remapped = {}
    with safe_open(os.path.join(src, "adapter_model.safetensors"), "pt") as f:
        for k in f.keys():
            remapped[k.replace("base_model.model.model.language_model.", "base_model.model.model.")] = f.get_tensor(k)
    save_file(remapped, os.path.join(dst, "adapter_model.safetensors"))
    return dst


def load_thechaos():
    tok = AutoTokenizer.from_pretrained(MODEL_DIR, trust_remote_code=True)
    if tok.pad_token_id is None:
        tok.pad_token_id = tok.eos_token_id

    qcfg = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
        llm_int8_enable_fp32_cpu_offload=True,
        llm_int8_skip_modules=["lm_head", "embed_tokens"],
    )
    dm = {
        "model.embed_tokens": "cpu",
        "model.layers": 0,
        "model.norm": 0,
        "model.rotary_emb": 0,
        "lm_head": "cpu",
    }
    base = AutoModelForCausalLM.from_pretrained(
        MODEL_DIR, quantization_config=qcfg, device_map=dm, dtype=torch.bfloat16
    )
    remove_hook_from_module(base, recurse=True)
    del base.hf_device_map

    base.model.embed_tokens = EmbedTrenCPU(
        _read_base_tensor(MODEL_DIR, "embed_tokens.weight").to(torch.bfloat16).contiguous()
    )
    w = _read_base_tensor(MODEL_DIR, "lm_head.weight").to(torch.bfloat16)
    head = nn.Linear(w.shape[1], w.shape[0], bias=False, dtype=torch.bfloat16)
    head.weight = nn.Parameter(w, requires_grad=False)
    base.lm_head = head.cuda()
    del w
    torch.cuda.empty_cache()

    model = PeftModel.from_pretrained(base, _prepare_causal_adapter(SRC_ADAPTER, CAUSAL_ADAPTER))
    model.eval()
    return model, tok


@torch.no_grad()
def predict_heat_probs(model, tok, prompt_input: str) -> dict[str, float]:
    """Chế độ 1 (nhanh, xác định): trả về phân phối xác suất nội tại trên 4 mức nhiệt."""
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt_input}]
    prompt_txt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    prefix_txt = prompt_txt + "[MUC_NHIET:"
    prefix_ids = tok(prefix_txt, add_special_tokens=False)["input_ids"]
    plen = len(prefix_ids)

    cand_seqs, cand_lens = [], []
    for h in HEAT_TIERS:
        full_ids = tok(prefix_txt + f" {h}]\n", add_special_tokens=False)["input_ids"]
        if full_ids[:plen] == prefix_ids:
            cand_seqs.append(full_ids)
            cand_lens.append(len(full_ids) - plen)
        else:
            suf = tok(f" {h}]\n", add_special_tokens=False)["input_ids"]
            cand_seqs.append(prefix_ids + suf)
            cand_lens.append(len(suf))

    pad_id = tok.pad_token_id
    max_l = max(len(s) for s in cand_seqs)
    ids = torch.tensor([s + [pad_id] * (max_l - len(s)) for s in cand_seqs], device="cuda")
    att = torch.tensor([[1] * len(s) + [0] * (max_l - len(s)) for s in cand_seqs], device="cuda")

    base_lm = model.base_model.model
    with torch.amp.autocast("cuda", dtype=torch.bfloat16):
        hidden = base_lm.model(input_ids=ids, attention_mask=att, use_cache=False).last_hidden_state
        tail_logits = base_lm.lm_head(hidden[:, plen - 1 : max_l - 1, :]).float()
    tail_logp = F.log_softmax(tail_logits, dim=-1)

    raw_ll = [
        sum(tail_logp[i, off, cand_seqs[i][plen + off]].item() for off in range(slen))
        for i, slen in enumerate(cand_lens)
    ]
    m_ll = max(raw_ll)
    exps = [math.exp(x - m_ll) for x in raw_ll]
    z = sum(exps)
    return {h: round(exps[i] / z, 4) for i, h in enumerate(HEAT_TIERS)}
```

---

## 6. Kết quả đo (Eval v2)

Toàn bộ chỉ số dưới đây được đo trực tiếp trên **RTX 4060 8 GB** trên bộ kiểm định đóng băng **Eval v2** (`108` video cách ly thuộc Vault A + B và `24` cặp đối chứng kịch bản thuộc Vault C).

### 6.1. Tổng thể (`108` video + `24` cặp đối chứng)

| Chỉ số | TheChaos Qwen3.5-9B v5 | Đoán đều (25%) | Tỷ lệ nền (prior) | Ý nghĩa |
| :--- | :---: | :---: | :---: | :--- |
| **Đoán đúng mức nhiệt (`heat_exact`)** | **56,48%** | 33,33% | 12,04% | Tỷ lệ đoán trúng chính xác 1 trong 4 mức nhiệt |
| **Lệch tối đa 1 bậc (`heat_within1`)** | **87,04%** | 73,15% | 66,67% | Hiếm khi đoán lệch xa khung nhiệt thực |
| **Macro-F1 mức nhiệt** | **45,56%** | 12,50% | 5,37% | Độ cân bằng trên cả 4 lớp nhiệt |
| **Brier Skill vs Uniform (`bss_uniform`)** | **+20,95%** | 0,00% | -4,96% | Xác suất đầu ra có giá trị dự báo thực |
| **Brier Skill vs Prior (`bss_prior`)** | **+14,57%** | -8,08% | -13,44% | Vượt xa cách đoán theo phân phối nền |
| **Phát hiện video nguội (`cold_auroc`)** | **78,82%** | 50,00% | 50,00% | Khả năng tách video dễ flop |
| **Tự tin sai (`false_conf`)** | **0,93%** | 0,00% | 0,00% | Gần như không báo ảo mức tin cậy cao |
| **Đối chứng kịch bản (`Vault C`, 24 cặp)** | **100,0% (24/24)** | 0,00% | 0,00% | `mean_debate_delta = +0,377`, `mean_cold_delta = +0,519` |
| **Tương đồng thái độ (`stance_sim_rich`)** | **78,65%** | 56,20% | 80,46% | Hơn đoán đều, nhưng **còn thấp hơn** đoán theo tỷ lệ nền |
| **Đúng định dạng / Lặp vòng (`slop/loop`)** | **100% / 0,0%** | — | — | Độ đa dạng câu chữ đạt `96,51%` |

**Cách đọc bảng cho đúng:**

- Tập `108` video gồm `43` thường, `36` nguội, `16` viral, `13` tranh cãi. Cách đoán "luôn là `thuong`" đã đạt `heat_exact` khoảng `39,8%` và `heat_within1` khoảng `85,2%`. Vì vậy `within1 = 87,04%` chỉ nhỉnh hơn chút; lợi thế rõ hơn nằm ở `heat_exact`, `cold_auroc` và Brier Skill.
- Cột "Đoán đều" đạt `33,33%` (không phải `25%`) vì khi bốn xác suất bằng nhau, phép đo chọn nhãn đứng đầu (`nguoi`, chiếm `36/108`).
- `24/24` ở Vault C là trên các cặp kịch bản đối chứng soạn sẵn, không phải bài đăng thật.

### 6.2. Tổng quát hóa sang kênh hoàn toàn mới (`Vault B`, `49` video)

- `heat_exact`: **`61,22%`**
- `heat_within1`: **`89,80%`**
- `cold_auroc`: **`91,57%`** (CI95: `81,99% – 99,55%`)
- `bss_vs_prior`: **`+25,97%`**
- `false_conf`: **`0,0%`**

Điểm trên tập kênh hoàn toàn mới cao hơn trung bình toàn tập cho thấy mô hình đánh giá dựa trên nội dung kịch bản, không phụ thuộc vào việc nhớ tên kênh.

### 6.3. Kiểm thử mù trên 2 video ngoài kho dữ liệu

- **`EGPLBoSakkY`** (*Đàm Đạo Culture*, không có sẵn kiến thức nền về nhân vật): `thuong 43,3%`, `viral 37,5%`, `nguoi 10,0%`, `tranh_cai 9,2%`; bắt đúng không khí cà khịa nhẹ và hoài niệm internet, không bị từ *"hãm hại"* đánh lừa sang drama.
- **`YJYHTQ-LRrw`** (*Khôn Như Chó*, đăng mới `16/12/2026`, `30.066` lượt xem trong ngày, `0` tranh cãi): `viral 39,26%`, `thuong 29,43%`, `nguoi 29,03%`, `tranh_cai 2,28%` (`0/20` lượt sinh tranh cãi); bắt đúng giọng đùa và chi tiết cuối kịch bản.

---

## 7. Giới hạn cần lưu ý khi vận hành

1. **Dè dặt với nhãn `tranh_cai`:** Trên tập đánh giá, mô hình dự đoán tỷ lệ `thuong` cao hơn thực tế (`62,0%` so với `39,8%`) và thận trọng khi gắn nhãn `tranh_cai` (`4,6%` so với `12,0%`). Khi đưa cho planner tham khảo, nên dùng **cả 4 giá trị xác suất liên tục `p_heat`** thay vì chỉ lấy nhãn cao nhất (`argmax`).
2. **Không dùng để kiểm chứng sự thật:** Mô hình chỉ phản ánh sức kích thích và khí quyển phản ứng từ văn bản; các tên riêng hoặc thông tin thực tế nó tự sinh ra trong phần bình luận mẫu không có giá trị kiến thức.
3. **Chưa kiểm định cho Facebook Fanpage:** Dữ liệu huấn luyện và Eval v2 đều từ YouTube. Dùng cho bài Fanpage càng chỉ nên coi là gợi ý, cần đối chiếu với số liệu thật của page.
4. **Phạm vi đầu vào:** Chỉ đọc văn bản kịch bản/phụ đề tiếng Việt theo phong cách YouTube; chưa xử lý hình ảnh (thumbnail, khung hình video) và không phản ánh biến động thuật toán phân phối của nền tảng theo thời điểm đăng.
