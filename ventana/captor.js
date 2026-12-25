// Corre en el hilo del sonido: junta el micrófono de a 32 milésimas y se lo pasa a la ventana.
class Captor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.trozo = new Float32Array(512);
    this.lleva = 0;
  }

  process(entradas) {
    for (const x of entradas[0][0] || []) {
      this.trozo[this.lleva++] = x;
      if (this.lleva === 512) {
        this.port.postMessage(this.trozo, [this.trozo.buffer]);
        this.trozo = new Float32Array(512);
        this.lleva = 0;
      }
    }
    return true;
  }
}

registerProcessor("captor", Captor);
