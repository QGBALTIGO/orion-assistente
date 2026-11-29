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

A pasta irmã `delivery-piper` inclui as mesmas seis frases em uma segunda voz, `pt_BR-faber-medium` do Piper, com dados de treinamento publicados como CC0. A comparação usa as mesmas transformações e o mesmo oráculo em ambas. A segunda pasta pode ser selecionada com `--inputs tests/fixtures/audio/delivery-piper`. O avaliador conserva a pontuação lexical e mede separadamente a preservação do sentido, incluindo quantidades, escopo de negação e o destino de uma correção. [Ficha da voz](https://huggingface.co/rhasspy/piper-voices/blob/main/pt/pt_BR/faber/medium/MODEL_CARD).
