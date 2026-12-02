import AppKit
let folder=CommandLine.arguments[1]
let image=NSImage(size:NSSize(width:1024,height:1024));image.lockFocus()
let rect=NSRect(x:0,y:0,width:1024,height:1024);let shape=NSBezierPath(roundedRect:rect.insetBy(dx:38,dy:38),xRadius:215,yRadius:215);shape.addClip()
NSGradient(colors:[NSColor(calibratedRed:0.12,green:0.08,blue:0.25,alpha:1),NSColor(calibratedRed:0.32,green:0.23,blue:0.63,alpha:1),NSColor(calibratedRed:0.17,green:0.29,blue:0.5,alpha:1)])!.draw(in:rect,angle:35)
let lens=NSBezierPath(ovalIn:NSRect(x:250,y:240,width:610,height:610));NSColor(white:1,alpha:0.08).setFill();lens.fill();NSColor(calibratedRed:0.83,green:0.72,blue:1,alpha:0.45).setStroke();lens.lineWidth=5;lens.stroke()
let glass=NSBezierPath(roundedRect:NSRect(x:160,y:290,width:700,height:380),xRadius:80,yRadius:80);NSGradient(colors:[NSColor(white:1,alpha:0.2),NSColor(white:1,alpha:0.045)])!.draw(in:glass,angle:-50);NSColor(white:1,alpha:0.35).setStroke();glass.lineWidth=3;glass.stroke()
for (i,h) in [60,100,155,235,315,190,260,130,205,120,65].enumerated(){let bar=NSBezierPath(roundedRect:NSRect(x:246+i*48,y:480-h/2,width:16,height:h),xRadius:8,yRadius:8);NSColor(calibratedRed:0.89,green:0.84,blue:1,alpha:0.95).setFill();bar.fill()}
image.unlockFocus()
let rep=NSBitmapImageRep(data:image.tiffRepresentation!)!
try! rep.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:folder+"/icon-1024.png"))
let iconset=folder+"/MyKaikou.iconset";try! FileManager.default.createDirectory(atPath:iconset,withIntermediateDirectories:true)
for size in [16,32,128,256,512]{for scale in [1,2]{let pixels=size*scale;let resized=NSImage(size:NSSize(width:pixels,height:pixels));resized.lockFocus();NSGraphicsContext.current?.imageInterpolation = .high;image.draw(in:NSRect(x:0,y:0,width:pixels,height:pixels));resized.unlockFocus();let bitmap=NSBitmapImageRep(data:resized.tiffRepresentation!)!;let suffix=scale==2 ? "@2x":"";try! bitmap.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:iconset+"/icon_\(size)x\(size)\(suffix).png"))}}
