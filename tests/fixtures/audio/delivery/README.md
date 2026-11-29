# Vozes sintéticas de delivery

Os arquivos Ogg/Opus foram sintetizados localmente com eSpeak NG, voz `pt-br`, entre 153 e 170 palavras por minuto. São seis falas com referência conhecida.

| Arquivo | Frase original |
|---|---|
| preco.ogg | Qual é o preço da água de vinte litros? |
| retirada.ogg | Não posso retirar. Preciso de entrega. |
| correcao.ogg | Quero dois botijões. Na verdade um só. |
| endereco.ogg | Entrega na rua das Flores, número cento e dois. |
| comprovante.ogg | Já paguei no Pix. Você pode conferir? |
| pendencia.ogg | Cadê minha entrega? Preciso falar com uma pessoa. |

O comando `python scripts/evaluate_delivery_audio.py --model /caminho/faster-whisper-base --output resultados.json` exige as dependências locais de `qr-transcriber` e FFmpeg. O avaliador verifica as palavras necessárias para manter o sentido de cada fala. Ele registra a transcrição integral dos dados sintéticos, termos ausentes e duração em cada condição. O provedor pago usado por aparelhos de assinatura tem um modelo e um caminho próprios.
