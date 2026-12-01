import { ArrowRight, Bot, CircleCheck, LockKeyhole, MessageCircle, ShieldCheck, Users } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button } from '../components/ui'

const steps = [
  { title: 'Bạn gọi, bot mới vào', text: 'Khi nhận tin đáng ngờ, bạn gọi Honeypot hoặc chuyển tiếp đoạn tin cần hỗ trợ. Bạn chọn nội dung được chia sẻ và có thể dừng bất cứ lúc nào.', icon: MessageCircle },
  { title: 'Agent tiếp chuyện giúp bạn', text: 'Agent đóng vai nạn nhân mồi, hỏi rõ đối phương là ai, muốn gì và đang dẫn đến bước nào. Bản đầu ưu tiên gợi ý câu trả lời để bạn duyệt trước khi gửi.', icon: Bot },
  { title: 'Một người gặp, nhiều người biết', text: 'Nếu bạn đồng ý đóng góp, hội thoại được chuyển thành kịch bản, che thông tin cá nhân và đưa qua kiểm duyệt. Cộng đồng nhận cảnh báo và bài luyện từ những chiêu đã ghi nhận.', icon: Users },
]

const platforms = [
  { name: 'Web', state: 'Đang có bản thử', text: 'Dán tin để kiểm tra, thử agent trong phòng phân tích, xem cảnh báo và luyện tập.' },
  { name: 'Điện thoại', state: 'Đã thử trên tổng đài nội bộ', text: 'Khi đang nghe, người nhận có thể chuyển cuộc gọi sang máy nhánh Honeypot rồi gác máy. Trợ lý xin đồng ý trước khi lưu bản chép lời. Chưa có số công cộng để gọi thử.' },
  { name: 'Telegram', state: 'Thử riêng theo danh sách cho phép', text: 'Sau /accept, bạn chuyển tiếp tin vào chat riêng với bot, nhận câu gợi ý rồi quyết định có gửi lại cho người kia hay không.' },
  { name: 'Zalo', state: 'Định hướng tích hợp', text: 'Cần xác minh quyền truy cập tin nhắn và cơ chế gọi bot mà nền tảng cho phép trước khi triển khai.' },
  { name: 'Facebook / Messenger', state: 'Định hướng tích hợp', text: 'Cần xác minh API và quyền ứng dụng. Chưa hỗ trợ nhắn thay trong hộp thư cá nhân.' },
]

export function AboutPage() {
  return (
    <div className="space-y-14 pb-6">
      <section className="grid items-center gap-8 rounded-[2rem] border border-line bg-card/80 p-6 md:p-10 lg:grid-cols-[1.15fr_1fr]">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-seal">Honeypot · Agent chống lừa đảo</p>
          <h1 className="mt-4 max-w-2xl font-display text-4xl leading-tight md:text-5xl">Có tin đáng ngờ?<br />Gọi một người bạn AI tiếp chuyện.</h1>
          <p className="mt-5 max-w-xl text-base leading-8 text-ink-soft">
              Bạn không cần tự đối phó một mình. Honeypot hướng tới một agent được bạn gọi hỗ trợ khi cần,
            giúp làm rõ chiêu trò và biến trải nghiệm đó thành kiến thức bảo vệ cộng đồng.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Button asChild variant="seal"><Link to="/phan-tich/demo">Thử agent trên web <ArrowRight size={16} aria-hidden="true" /></Link></Button>
            <Button asChild variant="ghost"><Link to="/">Kiểm tra một tin nhắn</Link></Button>
          </div>
          <p className="mt-4 text-xs leading-6 text-ink-soft">Mọi người có thể kiểm tra tin trên web. Phòng phân tích dành cho người vận hành; Telegram đang thử riêng.</p>
        </div>
        <figure className="overflow-hidden rounded-3xl border border-line bg-paper">
          <figcaption className="border-b border-line bg-ink px-5 py-4 text-sm text-paper">
            Minh họa kênh hỗ trợ riêng · chưa phải kết nối thật
          </figcaption>
          <div className="space-y-4 p-5 text-sm leading-6">
            <div className="mr-7 rounded-2xl rounded-tl-none bg-card p-4">
              <p className="mb-1 text-xs font-semibold text-ink-soft">Tin người lạ được bạn chuyển tiếp</p>
              Tài khoản của bạn bị khóa. Gửi mã xác thực để mở lại ngay.
            </div>
            <div className="ml-7 rounded-2xl rounded-tr-none bg-ink p-4 text-paper">
              <p className="mb-1 text-xs font-semibold text-paper/80">Bạn</p>
              @Honeypot giúp mình kiểm tra đoạn tin này.
            </div>
            <div className="mr-7 rounded-2xl border border-seal/30 bg-card p-4">
              <p className="mb-1 flex items-center gap-2 text-xs font-semibold text-seal"><Bot size={16} aria-hidden="true" /> Agent · câu trả lời để bạn duyệt</p>
              Bạn thuộc bộ phận nào, và mình có thể tự kiểm tra trên ứng dụng chính thức không?
            </div>
            <p className="flex items-start gap-2 text-xs text-ink-soft"><LockKeyhole className="mt-1 shrink-0" size={14} aria-hidden="true" /> Bạn kiểm soát việc gửi tin. Đóng góp cho cộng đồng là một lựa chọn riêng.</p>
          </div>
        </figure>
      </section>

      <section aria-labelledby="how-it-works">
        <p className="text-xs uppercase tracking-[0.16em] text-gold">Cách sản phẩm hướng tới hoạt động</p>
        <h2 id="how-it-works" className="mt-2 font-display text-3xl">Gọi hỗ trợ. Làm rõ chiêu trò. Chia sẻ bài học.</h2>
        <div className="mt-6 grid gap-4 md:grid-cols-3">
          {steps.map(({ title, text, icon: Icon }, index) => (
            <article key={title} className="dossier rounded-3xl p-6">
              <div className="flex items-center justify-between text-seal"><Icon size={26} aria-hidden="true" /><span className="font-display text-3xl text-line">0{index + 1}</span></div>
              <h3 className="mt-5 text-lg font-semibold">{title}</h3>
              <p className="mt-3 text-sm leading-7 text-ink-soft">{text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="grid gap-6 rounded-[2rem] bg-ink p-6 text-paper md:p-9 lg:grid-cols-2" aria-labelledby="community">
        <div>
          <Users size={30} aria-hidden="true" />
          <h2 id="community" className="mt-4 font-display text-3xl">Không chỉ giúp một cuộc trò chuyện.</h2>
          <p className="mt-4 text-sm leading-8 text-paper/85">Điều có ích lâu dài là cách kẻ lừa dẫn dắt: giả danh ai, gây áp lực thế nào, rồi yêu cầu làm gì. Đó là phần cộng đồng cần học để nhận ra tình huống tương tự.</p>
        </div>
        <div className="grid gap-3 self-center">
          {[
            ['Cảnh báo dễ hiểu', 'Nhận ra lời mở đầu, cờ đỏ và bước cần dừng lại.'],
            ['Luyện tập có tình huống', 'Thử phản ứng trong một cuộc thoại mô phỏng an toàn.'],
            ['Theo dõi chiêu đang xuất hiện', 'Cập nhật kịch bản đã được người duyệt kiểm tra.'],
          ].map(([title, text]) => (
            <div key={title} className="rounded-2xl border border-paper/20 p-4"><h3 className="font-semibold">{title}</h3><p className="mt-1 text-sm leading-6 text-paper/80">{text}</p></div>
          ))}
          <Link to="/canh-bao" className="mt-2 inline-flex items-center gap-2 text-sm font-semibold underline">Xem thư viện cảnh báo hiện có <ArrowRight size={16} aria-hidden="true" /></Link>
        </div>
      </section>

      <section aria-labelledby="platforms">
        <div className="max-w-2xl"><h2 id="platforms" className="font-display text-3xl">Bạn muốn dùng Honeypot ở đâu?</h2></div>
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          {platforms.map(({ name, state, text }, index) => (
            <article key={name} className="dossier rounded-3xl p-5">
              <p className={`text-xs font-semibold ${index === 0 ? 'text-pine' : 'text-gold'}`}>{state}</p>
              <h3 className="mt-2 text-xl font-semibold">{name}</h3><p className="mt-2 text-sm leading-7 text-ink-soft">{text}</p>
              {name === 'Telegram' && <>
                <a className="mt-3 inline-block font-semibold text-seal underline" href="https://t.me/Honeypot_bbot">Mở Honeypot trên Telegram</a>
                <details className="mt-3 text-sm leading-6"><summary className="cursor-pointer font-semibold">Khi nào bot trả lời thay tôi?</summary>
                  <p className="mt-2">Chế độ trả lời thay cần Telegram Business và người vận hành bật tính năng cho bản thử. Sau khi kết nối bot trong Chat Automation, chỉ chọn cuộc chat bạn muốn thử.</p>
                  <p className="mt-2">Gửi <code>/accept</code> riêng cho bot, rồi gửi <code>/honeypot_on</code> trong cuộc chat đã chọn. Người bên kia thấy lệnh này. Gửi <code>/honeypot_off</code> tại đó để lấy lại cuộc trò chuyện, hoặc <code>/stop</code> riêng cho bot để dừng tất cả.</p>
                </details>
              </>}
            </article>
          ))}
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2" aria-labelledby="control">
        <div className="dossier rounded-3xl p-6">
          <ShieldCheck className="text-pine" size={28} aria-hidden="true" />
          <h2 id="control" className="mt-4 font-display text-2xl">Bạn giữ quyền quyết định.</h2>
          <p className="mt-3 text-sm leading-7 text-ink-soft">Các nguyên tắc cần có trước khi mở tích hợp cho người dùng:</p>
          <ul className="mt-4 space-y-3 text-sm leading-7">
            {['Chỉ tiếp nhận đoạn hội thoại bạn chọn, không mặc định đọc toàn bộ hộp thư.', 'Tách quyền hỗ trợ trò chuyện khỏi quyền đóng góp dữ liệu.', 'Cho phép tạm dừng, thu hồi kết nối và yêu cầu xử lý dữ liệu.', 'Che thông tin cá nhân và kiểm duyệt trước khi phổ biến cho cộng đồng.'].map((text) => <li key={text} className="flex gap-3"><CircleCheck className="mt-1 shrink-0 text-pine" size={18} aria-hidden="true" /><span>{text}</span></li>)}
          </ul>
        </div>
        <div className="space-y-3">
          <h2 className="font-display text-2xl">Cần biết trước khi thử</h2>
          {[
            ['Hiện tại dùng được những gì?', 'Web đã có kiểm tra tin, agent trong phòng phân tích, trích kịch bản qua hàng chờ duyệt, cảnh báo và luyện tập. Demo có thể dùng mô hình thật hoặc chế độ mô phỏng tùy cấu hình. Phòng phân tích yêu cầu mã khi người vận hành bật bảo vệ.'],
            ['Bot có tự chuyển tiền hay cung cấp OTP không?', 'Không. Agent không thực hiện thanh toán, không cài ứng dụng theo lời người lạ và không cung cấp OTP thật. Khi nghi ngờ, bạn có thể dừng để xác minh qua kênh chính thức.'],
            ['Hội thoại có tự được đăng công khai không?', 'Kịch bản trích xuất phải qua hàng chờ kiểm duyệt. Với bản tích hợp dự kiến, đóng góp dữ liệu sẽ cần sự đồng ý riêng; nội dung cộng đồng tập trung vào chiêu trò đã được ẩn danh, không đăng nguyên hộp thư.'],
            ['Một tài khoản xuất hiện có chắc là kẻ lừa không?', 'Không. Chỉ dấu cần được xác minh thêm. Dấu hiệu nghi vấn và kết quả của AI không phải kết luận pháp lý về một cá nhân hay tổ chức.'],
          ].map(([question, answer]) => <details key={question} className="dossier rounded-2xl p-4"><summary className="cursor-pointer text-sm font-semibold leading-6">{question}</summary><p className="mt-3 text-sm leading-7 text-ink-soft">{answer}</p></details>)}
        </div>
      </section>

      <section className="rounded-[2rem] border border-seal/20 bg-card px-6 py-9 text-center">
        <h2 className="font-display text-3xl">Bắt đầu từ một tin nhắn đáng ngờ.</h2>
        <p className="mx-auto mt-3 max-w-xl text-sm leading-7 text-ink-soft">Thử công cụ web hôm nay, hoặc luyện nhận diện để biết khi nào cần dừng cuộc trò chuyện.</p>
        <div className="mt-5 flex flex-wrap justify-center gap-3"><Button asChild variant="seal"><Link to="/">Kiểm tra tin nhắn</Link></Button><Button asChild variant="ghost"><Link to="/luyen-tap">Luyện phản xạ</Link></Button></div>
      </section>
    </div>
  )
}
