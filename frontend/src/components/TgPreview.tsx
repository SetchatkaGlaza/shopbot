import { tgHtml } from "../lib/format";

/** Как сообщение будет выглядеть в Telegram. */
export function TgPreview({ text, photo, button, botName }: { text: string; photo?: string; button?: string; botName: string }) {
  return (
    <div className="tg-bg rounded-2xl p-4 min-h-[280px] flex flex-col justify-end">
      <div className="max-w-[340px]">
        <div className="bg-white rounded-2xl rounded-bl-md overflow-hidden shadow-sm">
          {photo && <img src={photo} alt="" className="w-full aspect-[4/3] object-cover" />}
          <div className="px-3.5 py-2.5 text-[14px] leading-[1.45] break-words">
            <div className="text-[13px] font-semibold text-brand mb-0.5">{botName}</div>
            {text ? <span dangerouslySetInnerHTML={{ __html: tgHtml(text) }} /> : <span className="text-muted">Текст сообщения…</span>}
            <span className="float-right text-[11px] text-[#8fa98a] mt-2 ml-2">12:00</span>
          </div>
        </div>
        {button && <div className="mt-1 rounded-xl bg-white/70 backdrop-blur text-center text-[14px] font-medium py-2.5 text-[#3c7b38]">{button} ↗</div>}
      </div>
    </div>
  );
}
